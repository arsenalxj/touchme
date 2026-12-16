using System;
using Forms = System.Windows.Forms;

namespace TouchMe;

internal sealed class TrayMenuCallbacks
{
    public required Action ToggleVisibility { get; init; }
    public required Action ToggleClickThroughLock { get; init; }
    public required Action<CharacterPose> SelectPose { get; init; }
    public required Action ToggleAutoPoseSwitch { get; init; }
    public required Action<WindowSizePreset> SelectSizePreset { get; init; }
    public required Action ResetToBottomRight { get; init; }
    public required Action ToggleAlwaysOnTop { get; init; }
    public required Action ToggleFollowMouse { get; init; }
    public required Action ToggleAutoIdle { get; init; }
    public required Action ToggleMute { get; init; }
    public required Action ToggleAutoStart { get; init; }
    public required Action QuitApp { get; init; }
}

internal static class TrayMenuBuilder
{
    public static void Populate(Forms.ContextMenuStrip menu, AppState state, bool autoStartEnabled, TrayMenuCallbacks cb)
    {
        while (menu.Items.Count > 0)
        {
            var index = menu.Items.Count - 1;
            var item = menu.Items[index];
            menu.Items.RemoveAt(index);
            item.Dispose();
        }

        var toggleVis = new Forms.ToolStripMenuItem(state.IsVisible ? "隐藏看板娘" : "显示看板娘");
        toggleVis.Click += (_, _) => cb.ToggleVisibility();
        menu.Items.Add(toggleVis);

        var lockThrough = new Forms.ToolStripMenuItem("锁定穿透（防误触）")
        {
            Checked = state.ClickThroughLocked
        };
        lockThrough.Click += (_, _) => cb.ToggleClickThroughLock();
        menu.Items.Add(lockThrough);

        menu.Items.Add(new Forms.ToolStripSeparator());

        // 姿态子菜单（5 姿 + 自动定时切换每 3 分钟）
        var poseMenu = new Forms.ToolStripMenuItem("姿态");
        foreach (var pose in CharacterPoseExtensions.All)
        {
            var p = pose;
            var item = new Forms.ToolStripMenuItem(p.GetTitle())
            {
                Checked = state.Pose == p
            };
            item.Click += (_, _) => cb.SelectPose(p);
            poseMenu.DropDownItems.Add(item);
        }
        poseMenu.DropDownItems.Add(new Forms.ToolStripSeparator());
        var autoSwitch = new Forms.ToolStripMenuItem("自动定时切换（每 3 分钟）")
        {
            Checked = state.AutoPoseSwitch
        };
        autoSwitch.Click += (_, _) => cb.ToggleAutoPoseSwitch();
        poseMenu.DropDownItems.Add(autoSwitch);
        menu.Items.Add(poseMenu);

        // 尺寸与位置子菜单
        var sizeMenu = new Forms.ToolStripMenuItem("尺寸与位置");
        foreach (var preset in WindowSizePresetExtensions.All)
        {
            var pr = preset;
            var item = new Forms.ToolStripMenuItem(pr.GetTitle())
            {
                Checked = state.SizePreset == pr
            };
            item.Click += (_, _) => cb.SelectSizePreset(pr);
            sizeMenu.DropDownItems.Add(item);
        }
        sizeMenu.DropDownItems.Add(new Forms.ToolStripSeparator());
        var resetPos = new Forms.ToolStripMenuItem("归位到右下角");
        resetPos.Click += (_, _) => cb.ResetToBottomRight();
        sizeMenu.DropDownItems.Add(resetPos);
        menu.Items.Add(sizeMenu);

        menu.Items.Add(new Forms.ToolStripSeparator());

        var onTop = new Forms.ToolStripMenuItem("始终置顶（全屏可见）")
        {
            Checked = state.AlwaysOnTop
        };
        onTop.Click += (_, _) => cb.ToggleAlwaysOnTop();
        menu.Items.Add(onTop);

        var follow = new Forms.ToolStripMenuItem("视线跟随鼠标")
        {
            Checked = state.FollowMouse
        };
        follow.Click += (_, _) => cb.ToggleFollowMouse();
        menu.Items.Add(follow);

        var idle = new Forms.ToolStripMenuItem("自动待机动作")
        {
            Checked = state.AutoIdle
        };
        idle.Click += (_, _) => cb.ToggleAutoIdle();
        menu.Items.Add(idle);

        var mute = new Forms.ToolStripMenuItem("静音")
        {
            Checked = state.Muted
        };
        mute.Click += (_, _) => cb.ToggleMute();
        menu.Items.Add(mute);

        var autoStart = new Forms.ToolStripMenuItem("开机自动启动")
        {
            Checked = autoStartEnabled
        };
        autoStart.Click += (_, _) => cb.ToggleAutoStart();
        menu.Items.Add(autoStart);

        menu.Items.Add(new Forms.ToolStripSeparator());

        var quit = new Forms.ToolStripMenuItem("退出 TouchMe");
        quit.Click += (_, _) => cb.QuitApp();
        menu.Items.Add(quit);
    }
}
