using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Threading;
using Windows.Foundation.Collections;
using Windows.Media.Core;
using Windows.Media.Playback;
using Windows.Media.SpeechSynthesis;

namespace TouchMe;

internal sealed class SpeechManager : IDisposable
{
    private readonly Dispatcher _dispatcher;
    private readonly string? _voiceDirectoryPath;

    private SpeechSynthesizer? _synthesizer;
    private MediaPlayer? _player;
    private VoiceInformation? _selectedVoice;

    private SpeechSynthesisStream? _currentStream;
    private MediaSource? _currentSource;

    private SpeechSession? _session;
    private bool _disposed;

    public event Action<int>? SpeechStarted;
    public event Action<int, int>? SpeechProgress;
    public event Action<int>? SpeechFinished;

    public string SelectedVoiceDescription { get; private set; } = "unavailable";

    public SpeechManager(Dispatcher dispatcher, string? voiceDirectoryPath = null)
    {
        _dispatcher = dispatcher;
        if (!string.IsNullOrWhiteSpace(voiceDirectoryPath) && Directory.Exists(voiceDirectoryPath))
        {
            _voiceDirectoryPath = voiceDirectoryPath;
        }
        InitializeEngine();
    }

    private void InitializeEngine()
    {
        try
        {
            _synthesizer = new SpeechSynthesizer();
            _selectedVoice = SelectBestChineseFemaleVoice();
            if (_selectedVoice is not null)
            {
                _synthesizer.Voice = _selectedVoice;
                SelectedVoiceDescription = $"{_selectedVoice.DisplayName} ({_selectedVoice.Language}, {_selectedVoice.Gender})";
            }
            else
            {
                SelectedVoiceDescription = $"{_synthesizer.Voice.DisplayName} ({_synthesizer.Voice.Language}, default)";
            }

            _synthesizer.Options.IncludeWordBoundaryMetadata = true;
            _synthesizer.Options.SpeakingRate = 0.94;
            _synthesizer.Options.AudioPitch = 0.96;
            _synthesizer.Options.AudioVolume = 0.95;
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"WinRT Speech init failed (mouth timeline will still work): {ex.Message}");
            _synthesizer?.Dispose();
            _synthesizer = null;
            SelectedVoiceDescription = "unavailable";
        }

        if (_voiceDirectoryPath is not null)
        {
            var clipCount = Directory.EnumerateFiles(_voiceDirectoryPath, "*.mp3").Count();
            if (clipCount > 0)
            {
                SelectedVoiceDescription = $"VoicePack ({clipCount} clips) + fallback {SelectedVoiceDescription}";
            }
        }
    }

    public void Speak(string text, int id, string? voiceKey = null)
    {
        var clean = text.Trim();
        if (string.IsNullOrEmpty(clean) || _disposed)
        {
            return;
        }

        var voiceFile = ResolveVoiceFilePath(voiceKey);
        if (voiceFile is not null)
        {
            Stop();
            _session = new SpeechSession(id);
            PlayVoiceFile(voiceFile, _session);
            return;
        }

        if (_synthesizer is null)
        {
            return;
        }

        Stop();
        _session = new SpeechSession(id);
        _ = SpeakAsync(clean, _session);
    }

    private string? ResolveVoiceFilePath(string? voiceKey)
    {
        if (_voiceDirectoryPath is null || string.IsNullOrWhiteSpace(voiceKey))
        {
            return null;
        }
        foreach (var ch in voiceKey)
        {
            var ok = (ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || ch == '_' || ch == '-';
            if (!ok) return null;
        }
        var path = Path.Combine(_voiceDirectoryPath, $"{voiceKey}.mp3");
        return File.Exists(path) ? path : null;
    }

    private void PlayVoiceFile(string filePath, SpeechSession session)
    {
        try
        {
            _currentSource = MediaSource.CreateFromUri(new Uri(filePath));
            var item = new MediaPlaybackItem(_currentSource);
            var player = _player = new MediaPlayer();
            player.AudioCategory = MediaPlayerAudioCategory.Speech;
            player.Volume = 0.96;
            player.MediaOpened += (_, _) => _dispatcher.InvokeAsync(() => session.Start(SpeechStarted));
            player.MediaEnded += (_, _) => _dispatcher.InvokeAsync(() => CompleteIfCurrent(session));
            player.MediaFailed += (_, args) =>
            {
                var error = $"{args.Error} - {args.ErrorMessage}";
                _dispatcher.InvokeAsync(() => CompleteIfCurrent(session, error));
            };
            player.Source = item;
            player.Play();
        }
        catch (Exception ex)
        {
            CompleteIfCurrent(session, ex.Message);
        }
    }

    public void Stop()
    {
        var session = _session;
        _session = null;
        session?.Finish(_disposed ? null : SpeechFinished);
        ReleasePlayback();
    }

    private async Task SpeakAsync(string text, SpeechSession session)
    {
        // Continue on the UI dispatcher, where Speak, Stop and Dispose own the playback state.
        try
        {
            var stream = await _synthesizer!.SynthesizeTextToStreamAsync(text);
            if (!session.IsActive)
            {
                stream.Dispose();
                return;
            }

            _currentStream = stream;
            _currentSource = MediaSource.CreateFromStream(stream, stream.ContentType);
            var item = new MediaPlaybackItem(_currentSource);
            AttachMetadataHandlers(item, session);

            // Player events carry no source ID. Never reuse a player for a new utterance.
            var player = _player = new MediaPlayer();
            player.AudioCategory = MediaPlayerAudioCategory.Speech;
            player.Volume = 0.95;
            player.MediaOpened += (_, _) => _dispatcher.InvokeAsync(() => session.Start(SpeechStarted));
            player.MediaEnded += (_, _) => _dispatcher.InvokeAsync(() => CompleteIfCurrent(session));
            player.MediaFailed += (_, args) =>
            {
                var error = $"{args.Error} - {args.ErrorMessage}";
                _dispatcher.InvokeAsync(() => CompleteIfCurrent(session, error));
            };
            player.Source = item;
            player.Play();
        }
        catch (Exception ex)
        {
            CompleteIfCurrent(session, ex.Message);
        }
    }

    private void AttachMetadataHandlers(MediaPlaybackItem item, SpeechSession session)
    {
        void RegisterTrack(MediaPlaybackItem playbackItem, int index)
        {
            if (index < 0 || index >= playbackItem.TimedMetadataTracks.Count)
            {
                return;
            }
            var track = playbackItem.TimedMetadataTracks[index];
            track.CueEntered += (sender, args) =>
            {
                if (sender.TimedMetadataKind != TimedMetadataKind.Speech)
                {
                    return;
                }
                if (args.Cue is SpeechCue cue && cue.StartPositionInInput is int charIndex)
                {
                    _dispatcher.InvokeAsync(() => session.Progress(charIndex, SpeechProgress));
                }
            };
            playbackItem.TimedMetadataTracks.SetPresentationMode(
                (uint)index,
                TimedMetadataTrackPresentationMode.ApplicationPresented);
        }

        item.TimedMetadataTracksChanged += (sender, args) =>
        {
            if (args.CollectionChange == CollectionChange.ItemInserted)
            {
                RegisterTrack(sender, (int)args.Index);
            }
            else if (args.CollectionChange == CollectionChange.Reset)
            {
                for (var i = 0; i < sender.TimedMetadataTracks.Count; i++)
                {
                    RegisterTrack(sender, i);
                }
            }
        };

        for (var i = 0; i < item.TimedMetadataTracks.Count; i++)
        {
            RegisterTrack(item, i);
        }
    }

    private void CompleteIfCurrent(SpeechSession session, string? error = null)
    {
        if (!session.IsActive) return;
        if (error is not null) RuntimeLogger.Log($"WinRT Speech failed: {error}");
        Stop();
    }

    private void ReleasePlayback()
    {
        _player?.Dispose();
        _player = null;
        _currentSource?.Dispose();
        _currentSource = null;
        _currentStream?.Dispose();
        _currentStream = null;
    }

    private static VoiceInformation? SelectBestChineseFemaleVoice()
    {
        var zhVoices = SpeechSynthesizer.AllVoices
            .Where(v => v.Language.StartsWith("zh", StringComparison.OrdinalIgnoreCase))
            .ToList();
        if (zhVoices.Count == 0)
        {
            return null;
        }

        string[] femaleKeywords =
        [
            "xiaoxiao", "yaoyao", "huihui", "xiaoyi", "yating", "hanhan", "tracy", "tingting", "meijia"
        ];
        string[] qualityKeywords = ["natural", "neural", "online"];

        int Score(VoiceInformation v)
        {
            var s = 0;
            var lang = v.Language.ToLowerInvariant();
            var name = v.DisplayName.ToLowerInvariant();
            var id = v.Id.ToLowerInvariant();

            if (lang is "zh-cn" or "zh_cn") s += 50;
            else if (lang.StartsWith("zh-hans", StringComparison.Ordinal)) s += 40;
            else s += 15;

            if (femaleKeywords.Any(k => name.Contains(k, StringComparison.Ordinal) || id.Contains(k, StringComparison.Ordinal)))
            {
                s += 35;
            }
            if (v.Gender == VoiceGender.Female) s += 25;
            else if (v.Gender == VoiceGender.Male) s -= 40;

            if (qualityKeywords.Any(k => name.Contains(k, StringComparison.Ordinal) || id.Contains(k, StringComparison.Ordinal)))
            {
                s += 30;
            }
            return s;
        }

        return zhVoices.MaxBy(Score);
    }

    public void Dispose()
    {
        if (_disposed) return;
        _disposed = true;
        Stop();
        _synthesizer?.Dispose();
        _synthesizer = null;
    }
}
