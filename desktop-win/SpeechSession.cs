using System;

namespace TouchMe;

// One token per utterance. Only the UI dispatcher may deliver or cancel callbacks.
internal sealed class SpeechSession(int id)
{
    private bool _started;
    public bool IsActive { get; private set; } = true;

    public void Start(Action<int>? notify)
    {
        if (!IsActive || _started) return;
        _started = true;
        notify?.Invoke(id);
    }

    public void Progress(int charIndex, Action<int, int>? notify)
    {
        if (IsActive) notify?.Invoke(id, charIndex);
    }

    public void Finish(Action<int>? notify)
    {
        if (!IsActive) return;
        IsActive = false;
        notify?.Invoke(id);
    }
}
