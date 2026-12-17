import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARTS_DIR = ROOT / "parts"
OUT_HTML = ROOT / "index.html"


def to_data_uri(filename):
    path = PARTS_DIR / filename
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:image/png;base64,{b64}"


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>金美庭 · Live2D 拆件与网格驱动预览</title>
<style>
  /* 中国传统色语义化 Token（来源：zhongguo-traditional-colors 742 色库） */
  :root[data-theme="light"] {
    --bg-canvas: #EDE3E7;      /* 马鞭草紫 */
    --bg-stage-top: #F2E7E5;   /* 淡藤萝紫 */
    --bg-stage-bot: #E9D7DF;   /* 丁香淡紫 */
    --bg-surface: #FBEEE2;     /* 淡米粉 */
    --bg-control: #F2E7E5;     /* 淡藤萝紫 */
    --border-subtle: #D4C4B7;  /* 晓灰 */
    --text-primary: #36282B;   /* 苍蝇灰 */
    --text-secondary: #73575C; /* 鼠背灰 */
    --accent: #815C94;         /* 蕈紫 */
    --accent-soft: rgba(129, 92, 148, 0.14);
    --accent-text: #FBF2E3;    /* 粉白 */
    --mesh-line: rgba(129, 92, 148, 0.52);
    --bubble-shadow: rgba(54, 40, 43, 0.11);
  }

  :root[data-theme="dark"] {
    --bg-canvas: #30161C;      /* 卵石紫 */
    --bg-stage-top: #382129;   /* 磨石紫 */
    --bg-stage-bot: #2B1216;   /* 李紫 */
    --bg-surface: #382129;     /* 磨石紫 */
    --bg-control: #4B1E2F;     /* 海象紫 */
    --border-subtle: #5D3131;  /* 貂紫 */
    --text-primary: #EDE3E7;   /* 马鞭草紫 */
    --text-secondary: #E0C8D1; /* 淡青紫 */
    --accent: #BC84A8;         /* 青蛤壳紫 */
    --accent-soft: rgba(188, 132, 168, 0.18);
    --accent-text: #2B1216;    /* 李紫 */
    --mesh-line: rgba(200, 173, 196, 0.56);
    --bubble-shadow: rgba(15, 5, 10, 0.36);
  }

  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }

  html, body {
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: var(--bg-canvas);
    color: var(--text-primary);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }

  .app {
    display: flex;
    width: 100%;
    height: 100%;
  }

  /* 左侧主舞台 */
  .stage-wrap {
    position: relative;
    flex: 1;
    height: 100%;
    background: radial-gradient(circle at 50% 34%, var(--bg-stage-top) 0%, var(--bg-stage-bot) 100%);
    overflow: hidden;
    cursor: grab;
  }

  .stage-wrap:active {
    cursor: grabbing;
  }

  canvas#glCanvas {
    display: block;
    width: 100%;
    height: 100%;
  }

  canvas#zoneCanvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    z-index: 7;
    display: none;
  }

  canvas#zoneCanvas.visible {
    display: block;
  }

  /* 顶部极简浮层条 */
  .top-bar {
    position: absolute;
    top: 16px;
    left: 20px;
    right: 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    pointer-events: none;
    z-index: 10;
  }

  .brand {
    pointer-events: auto;
    display: flex;
    align-items: baseline;
    gap: 10px;
    padding: 8px 14px;
    border-radius: 10px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
  }

  .brand-title {
    font-size: 15px;
    font-weight: 600;
    letter-spacing: 0.02em;
  }

  .brand-sub {
    font-size: 12px;
    color: var(--text-secondary);
  }

  .top-actions {
    pointer-events: auto;
    display: flex;
    gap: 8px;
  }

  .btn {
    appearance: none;
    border: 1px solid var(--border-subtle);
    background: var(--bg-surface);
    color: var(--text-primary);
    padding: 7px 12px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: background 140ms ease, border-color 140ms ease, color 140ms ease;
  }

  .btn:hover {
    border-color: var(--accent);
    background: var(--bg-control);
  }

  .btn.active {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-text);
  }

  /* 爆炸视图图层标注 */
  .explode-tags {
    position: absolute;
    inset: 0;
    pointer-events: none;
    opacity: 0;
    transition: opacity 260ms ease;
    z-index: 6;
  }

  .explode-tags.visible {
    opacity: 1;
  }

  .layer-tag {
    position: absolute;
    transform: translate(-50%, -50%);
    padding: 4px 10px;
    border-radius: 6px;
    background: var(--bg-surface);
    border: 1px solid var(--accent);
    color: var(--text-primary);
    font-size: 12px;
    font-weight: 500;
    white-space: nowrap;
  }

  /* 左下角轻提示 */
  .stage-hint {
    position: absolute;
    left: 20px;
    bottom: 16px;
    padding: 6px 12px;
    border-radius: 8px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    font-size: 12px;
    color: var(--text-secondary);
    pointer-events: none;
    z-index: 8;
    transition: opacity 200ms ease;
  }

  /* 头部上方说话气泡（动态锚定头顶，不挡住人物与口型） */
  .subtitle-bar {
    position: absolute;
    left: 0;
    top: 0;
    max-width: min(380px, calc(100% - 36px));
    padding: 8px 15px;
    border-radius: 12px;
    background: var(--bg-surface);
    border: 1px solid var(--accent);
    box-shadow: 0 4px 14px var(--bubble-shadow);
    color: var(--text-primary);
    font-size: 13.5px;
    font-weight: 500;
    line-height: 1.45;
    letter-spacing: 0.02em;
    text-align: center;
    opacity: 0;
    pointer-events: none;
    transform: translateY(6px) scale(0.97);
    transform-origin: var(--tail-x, 50%) calc(100% + 7px);
    transition: opacity 180ms cubic-bezier(0.22, 1, 0.36, 1),
                transform 200ms cubic-bezier(0.22, 1, 0.36, 1);
    z-index: 11;
    white-space: normal;
    word-break: break-word;
  }

  .subtitle-bar::after {
    content: "";
    position: absolute;
    width: 9px;
    height: 9px;
    background: var(--bg-surface);
    border-right: 1px solid var(--accent);
    border-bottom: 1px solid var(--accent);
    left: var(--tail-x, 50%);
    bottom: -5px;
    transform: translateX(-50%) rotate(45deg);
    border-bottom-right-radius: 2px;
  }

  .subtitle-bar[data-placement="right"] {
    transform: translateX(-6px) scale(0.97);
    transform-origin: -7px var(--tail-y, 50%);
    text-align: left;
  }

  .subtitle-bar[data-placement="right"]::after {
    left: -5px;
    bottom: auto;
    top: var(--tail-y, 50%);
    transform: translateY(-50%) rotate(135deg);
  }

  .subtitle-bar[data-placement="left"] {
    transform: translateX(6px) scale(0.97);
    transform-origin: calc(100% + 7px) var(--tail-y, 50%);
    text-align: left;
  }

  .subtitle-bar[data-placement="left"]::after {
    left: auto;
    right: -5px;
    bottom: auto;
    top: var(--tail-y, 50%);
    transform: translateY(-50%) rotate(-45deg);
  }

  .subtitle-bar.visible {
    opacity: 1;
    transform: translate(0, 0) scale(1);
  }

  @media (prefers-reduced-motion: reduce) {
    .subtitle-bar { transition: none; }
  }

  .say-row {
    display: flex;
    gap: 6px;
    margin-top: 8px;
  }

  .say-input {
    flex: 1;
    min-width: 0;
    padding: 6px 9px;
    border-radius: 7px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-control);
    color: var(--text-primary);
    font-size: 12px;
    outline: none;
  }

  .say-input:focus {
    border-color: var(--accent);
  }

  /* 右侧参数面板 */
  .sidebar {
    width: 300px;
    height: 100%;
    background: var(--bg-surface);
    border-left: 1px solid var(--border-subtle);
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    transition: width 220ms ease, opacity 180ms ease;
    z-index: 12;
  }

  .sidebar.collapsed {
    width: 0;
    border-left: none;
    opacity: 0;
    overflow: hidden;
  }

  .panel-section {
    padding: 12px 16px;
    border-bottom: 1px solid var(--border-subtle);
  }

  .panel-section:last-child {
    border-bottom: none;
  }

  .section-title {
    font-size: 12px;
    font-weight: 600;
    color: var(--text-secondary);
    margin-bottom: 9px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .seg-group {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 6px;
  }

  .seg-group.three {
    grid-template-columns: repeat(3, 1fr);
  }

  .seg-btn {
    appearance: none;
    border: 1px solid var(--border-subtle);
    background: var(--bg-control);
    color: var(--text-primary);
    padding: 7px 6px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: background 140ms ease, border-color 140ms ease, color 140ms ease;
  }

  .seg-btn:hover {
    border-color: var(--accent);
  }

  .seg-btn.active {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-text);
  }

  .action-row {
    display: flex;
    gap: 6px;
    margin-top: 6px;
  }

  .action-row .seg-btn {
    flex: 1;
  }

  /* 参数滑块 */
  .slider-item {
    margin-bottom: 8px;
  }

  .slider-item:last-child {
    margin-bottom: 0;
  }

  .slider-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 3px;
    font-size: 12px;
  }

  .slider-val {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    color: var(--text-secondary);
  }

  input[type="range"] {
    width: 100%;
    height: 4px;
    appearance: none;
    background: var(--border-subtle);
    border-radius: 999px;
    outline: none;
    cursor: pointer;
  }

  input[type="range"]::-webkit-slider-thumb {
    appearance: none;
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: var(--accent);
    border: 2px solid var(--bg-surface);
    cursor: pointer;
  }

  .toggle-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 5px 0;
    font-size: 13px;
  }

  .switch {
    position: relative;
    width: 36px;
    height: 20px;
    display: inline-block;
  }

  .switch input {
    opacity: 0;
    width: 0;
    height: 0;
  }

  .switch-track {
    position: absolute;
    inset: 0;
    border-radius: 999px;
    background: var(--border-subtle);
    cursor: pointer;
    transition: background 160ms ease;
  }

  .switch-track::after {
    content: "";
    position: absolute;
    top: 2px;
    left: 2px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: var(--bg-surface);
    transition: transform 160ms ease;
  }

  .switch input:checked + .switch-track {
    background: var(--accent);
  }

  .switch input:checked + .switch-track::after {
    transform: translateX(16px);
  }

  /* 拆件清单 */
  .part-list {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }

  .part-chip {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 5px 9px;
    border-radius: 6px;
    background: var(--bg-control);
    border: 1px solid var(--border-subtle);
    font-size: 12px;
  }

  .part-chip span:last-child {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    color: var(--text-secondary);
  }

  @media (max-width: 820px) {
    .app {
      flex-direction: column;
    }
    .sidebar {
      width: 100%;
      height: 40%;
      border-left: none;
      border-top: 1px solid var(--border-subtle);
    }
    .sidebar.collapsed {
      height: 0;
      width: 100%;
    }
  }
</style>
</head>
<body>
<div class="app">
  <main class="stage-wrap" id="stageWrap">
    <div class="top-bar">
      <div class="brand">
        <span class="brand-title">金美庭</span>
        <span class="brand-sub">Live2D 拆件 + WebGL 网格驱动</span>
      </div>
      <div class="top-actions">
        <button class="btn" id="btnTheme" type="button">深色舞台</button>
        <button class="btn" id="btnTogglePanel" type="button">收起面板</button>
      </div>
    </div>

    <canvas id="glCanvas"></canvas>
    <canvas id="zoneCanvas"></canvas>

    <div class="explode-tags" id="explodeTags">
      <div class="layer-tag" id="tagBody">层 1 · 补全躯干与四肢</div>
      <div class="layer-tag" id="tagHead">层 2 · 独立头部与紫发</div>
      <div class="layer-tag" id="tagBlink">层 3 · 局部闭眼差分</div>
      <div class="layer-tag" id="tagMouth">层 4 · 局部说话口型</div>
    </div>

    <div class="subtitle-bar" id="subtitleBar"></div>
    <div class="stage-hint" id="stageHint">抱胸站姿：点发顶 · 眼镜 · 脸颊 · 锁骨 · 胸口 · 抱胸手 · 腰部 · 肚脐 · 臀部 · 裆部 · 大腿 · 小腿 · 红底高跟</div>
  </main>

  <aside class="sidebar" id="sidebar">
    <section class="panel-section">
      <div class="section-title">姿态与视角</div>
      <div class="seg-group three">
        <button class="seg-btn active" id="poseCrossed" type="button">抱胸站姿</button>
        <button class="seg-btn" id="poseStandard" type="button">标准站姿</button>
        <button class="seg-btn" id="poseSitting" type="button">高管坐姿</button>
      </div>
      <div class="seg-group three" style="margin-top:6px;">
        <button class="seg-btn" id="posePurpleSofa" type="button">紫裙·靠沙发</button>
        <button class="seg-btn" id="posePurpleKneel" type="button">紫裙·跪地</button>
        <button class="seg-btn" id="posePurpleFloor" type="button">紫裙·坐地</button>
      </div>
      <div class="seg-group" style="margin-top:6px;">
        <button class="seg-btn active" id="viewFull" type="button">全身立绘</button>
        <button class="seg-btn" id="viewPortrait" type="button">半身特写</button>
      </div>
      <div class="seg-group three" style="margin-top:6px;">
        <button class="seg-btn active" id="modeNormal" type="button">正常合成</button>
        <button class="seg-btn" id="modeExplode" type="button">拆件透视</button>
        <button class="seg-btn" id="modeMesh" type="button">网格线框</button>
      </div>
      <div class="action-row">
        <button class="seg-btn" id="btnBlinkNow" type="button">眨眼一次</button>
        <button class="seg-btn" id="btnSpeakDemo" type="button">说一句</button>
        <button class="seg-btn" id="btnFootTap" type="button" style="display:none;">翘腿荡鞋</button>
      </div>
      <div class="say-row">
        <input class="say-input" id="txtSay" type="text" placeholder="输入台词让她对口型说出来…" maxlength="36" />
        <button class="btn" id="btnSayCustom" type="button">朗读</button>
      </div>
    </section>

    <section class="panel-section">
      <div class="section-title">驱动与声音</div>
      <div class="toggle-row">
        <span>鼠标跟随视线</span>
        <label class="switch">
          <input type="checkbox" id="chkFollow" checked />
          <span class="switch-track"></span>
        </label>
      </div>
      <div class="toggle-row">
        <span>自动呼吸与随机眨眼</span>
        <label class="switch">
          <input type="checkbox" id="chkAuto" checked />
          <span class="switch-track"></span>
        </label>
      </div>
      <div class="toggle-row">
        <span>御姐语音朗读 (TTS)</span>
        <label class="switch">
          <input type="checkbox" id="chkVoice" checked />
          <span class="switch-track"></span>
        </label>
      </div>
      <div class="toggle-row">
        <span>显示点击热区</span>
        <label class="switch">
          <input type="checkbox" id="chkShowZones" />
          <span class="switch-track"></span>
        </label>
      </div>
    </section>

    <section class="panel-section">
      <div class="section-title">
        <span>Live2D 核心参数</span>
        <button class="btn" id="btnReset" type="button" style="padding:3px 8px;">重置</button>
      </div>

      <div class="slider-item">
        <div class="slider-head"><span>转头左右 (Angle X)</span><span class="slider-val" id="valAngleX">0.0</span></div>
        <input type="range" id="slAngleX" min="-30" max="30" step="0.5" value="0" />
      </div>

      <div class="slider-item">
        <div class="slider-head"><span>抬头低头 (Angle Y)</span><span class="slider-val" id="valAngleY">0.0</span></div>
        <input type="range" id="slAngleY" min="-30" max="30" step="0.5" value="0" />
      </div>

      <div class="slider-item">
        <div class="slider-head"><span>歪头角度 (Angle Z)</span><span class="slider-val" id="valAngleZ">0.0</span></div>
        <input type="range" id="slAngleZ" min="-20" max="20" step="0.5" value="0" />
      </div>

      <div class="slider-item">
        <div class="slider-head"><span>闭眼程度 (Eye Blink)</span><span class="slider-val" id="valBlink">0.00</span></div>
        <input type="range" id="slBlink" min="0" max="1" step="0.02" value="0" />
      </div>

      <div class="slider-item">
        <div class="slider-head"><span>说话口型 (Mouth Open)</span><span class="slider-val" id="valMouth">0.00</span></div>
        <input type="range" id="slMouth" min="0" max="1" step="0.02" value="0" />
      </div>

      <div class="slider-item" id="footSliderRow" style="display:none;">
        <div class="slider-head"><span id="lblFootSlider">翘腿荡鞋 (Leg Sway)</span><span class="slider-val" id="valFoot">0.00</span></div>
        <input type="range" id="slFoot" min="0" max="1" step="0.02" value="0" />
      </div>

      <div class="slider-item">
        <div class="slider-head"><span>发丝与柔体物理</span><span class="slider-val" id="valPhysics">1.00</span></div>
        <input type="range" id="slPhysics" min="0" max="1.6" step="0.05" value="1.0" />
      </div>
    </section>

    <section class="panel-section">
      <div class="section-title">已拆出透明部件 (RGBA)</div>
      <div class="part-list">
        <div class="part-chip"><span>抱胸补全躯干</span><span>body_arms_crossed.png</span></div>
        <div class="part-chip"><span>高管坐姿躯干</span><span>body_sitting.png</span></div>
        <div class="part-chip"><span>坐姿膝下前景腿</span><span>leg_sitting_fg.png</span></div>
        <div class="part-chip"><span>纯净脸底与紫发</span><span>head_base.png</span></div>
        <div class="part-chip"><span>双侧 4 层果冻眼</span><span>eye_L/R_sclera/iris/gloss/lash</span></div>
        <div class="part-chip"><span>独立 3D 半框眼镜</span><span>glasses.png</span></div>
        <div class="part-chip"><span>闭眼羽化贴片</span><span>eyes_closed_patch.png</span></div>
        <div class="part-chip"><span>张口羽化贴片</span><span>mouth_open_patch.png</span></div>
        <div class="part-chip"><span>紫裙靠沙发主体</span><span>purple_sofa_body.png</span></div>
        <div class="part-chip"><span>紫裙裸足前景层</span><span>purple_sofa_feet_fg.png</span></div>
        <div class="part-chip"><span>紫裙跪地 S 曲线</span><span>purple_kneel.png</span></div>
        <div class="part-chip"><span>紫裙坐地斜角后撑</span><span>purple_floor.png</span></div>
        <div class="part-chip"><span>紫裙坐地膝下前景腿</span><span>purple_floor_leg_fg.png</span></div>
        <div class="part-chip"><span>紫裙三姿果冻眼+闭眼</span><span>purple_eyes/* (27 张)</span></div>
      </div>
    </section>
  </aside>
</div>

<script>
const PART_ASSETS = {
  bodyCrossed: "__BODY_CROSSED_DATA_URI__",
  bodyStandard: "__BODY_DATA_URI__",
  bodySitting: "__BODY_SITTING_DATA_URI__",
  legSittingFg: "__LEG_SITTING_FG_DATA_URI__",
  head: "__HEAD_BASE_DATA_URI__",
  eyeLSclera: "__EYE_L_SCLERA_DATA_URI__",
  eyeRSclera: "__EYE_R_SCLERA_DATA_URI__",
  eyeLIris: "__EYE_L_IRIS_DATA_URI__",
  eyeRIris: "__EYE_R_IRIS_DATA_URI__",
  eyeLGloss: "__EYE_L_GLOSS_DATA_URI__",
  eyeRGloss: "__EYE_R_GLOSS_DATA_URI__",
  eyeLLash: "__EYE_L_LASH_DATA_URI__",
  eyeRLash: "__EYE_R_LASH_DATA_URI__",
  glasses: "__GLASSES_DATA_URI__",
  blink: "__BLINK_DATA_URI__",
  mouth: "__MOUTH_DATA_URI__",
  purpleSofaBody: "__PURPLE_SOFA_BODY_DATA_URI__",
  purpleSofaHead: "__PURPLE_SOFA_HEAD_DATA_URI__",
  purpleSofaMouth: "__PURPLE_SOFA_MOUTH_DATA_URI__",
  purpleSofaFeet: "__PURPLE_SOFA_FEET_DATA_URI__",
  purpleKneel: "__PURPLE_KNEEL_DATA_URI__",
  purpleKneelHead: "__PURPLE_KNEEL_HEAD_DATA_URI__",
  purpleKneelMouth: "__PURPLE_KNEEL_MOUTH_DATA_URI__",
  purpleFloor: "__PURPLE_FLOOR_DATA_URI__",
  purpleFloorHead: "__PURPLE_FLOOR_HEAD_DATA_URI__",
  purpleFloorMouth: "__PURPLE_FLOOR_MOUTH_DATA_URI__",
  purpleFloorHandFg: "__PURPLE_FLOOR_HAND_FG_DATA_URI__",
  purpleFloorLegFg: "__PURPLE_FLOOR_LEG_FG_DATA_URI__"
};
const PURPLE_EYE_ASSETS = __PURPLE_EYE_ASSETS_JSON__;

const HEAD_V2 = __HEAD_V2_MANIFEST_JSON__;
const PURPLE_POSES = __PURPLE_POSES_MANIFEST_JSON__;

const TOTAL_TEXTURES = Object.keys(PART_ASSETS).length + Object.keys(PURPLE_EYE_ASSETS).length;
// Measured exact sitting head & knee-joint alignment on 756x1344 canvas (0px seamless fit)
const SITTING_HEAD_SCALE = 0.945;
const SITTING_PIVOT_U = 512.0 / 756.0; // 0.6772
const SITTING_PIVOT_V = 321.0 / 1344.0; // 0.2388 (snug relaxed reclined neck length)
const SITTING_KNEE_U = 340.0 / 756.0;  // 0.4497
const SITTING_KNEE_V = 618.0 / 1344.0; // 0.4598

const IMG_W = 756;
const IMG_H = 1344;
const ASPECT = IMG_W / IMG_H; // 0.5625

// WebGL2 + Hardware Stencil Buffer setup (falls back cleanly to WebGL1 with stencil)
const canvas = document.getElementById("glCanvas");
const stageWrap = document.getElementById("stageWrap");
const glOpts = { alpha: true, antialias: true, stencil: true, premultipliedAlpha: true };
const gl = canvas.getContext("webgl2", glOpts) || canvas.getContext("webgl", glOpts);

if (!gl) {
  alert("当前浏览器不支持 WebGL，无法渲染网格变形。");
}

const VS_SRC = `
  attribute vec2 a_pos;
  attribute vec2 a_uv;
  uniform vec2 u_resolution;
  uniform vec2 u_offset;
  uniform float u_scale;
  varying vec2 v_uv;
  void main() {
    // a_pos is in normalized character space: x in [-0.5*aspect, 0.5*aspect], y in [-0.5, 0.5] (y down)
    vec2 px = a_pos * u_scale + u_offset;
    vec2 clip = (px / u_resolution) * 2.0 - 1.0;
    gl_Position = vec4(clip.x, -clip.y, 0.0, 1.0);
    v_uv = a_uv;
  }
`;

const FS_TEX_SRC = `
  precision mediump float;
  uniform sampler2D u_tex;
  uniform float u_opacity;
  uniform float u_blush;
  uniform vec2 u_cheekL;
  uniform vec2 u_cheekR;
  uniform vec2 u_cheekRad;
  uniform float u_trimCollar;
  uniform float u_alphaCutoff;
  uniform float u_glassesGlint;
  varying vec2 v_uv;
  void main() {
    vec4 c = texture2D(u_tex, v_uv);
    if (u_alphaCutoff > 0.0 && c.a < u_alphaCutoff) discard;
    // Non-destructively trim standing-pose collar slivers AND floating below-chin shadow tab on sitting pose
    if (u_trimCollar > 0.5) {
      // 1) Trim the 15x7px standing chin-cast-shadow tab hanging below chin tip (v > 0.1976, |u-0.5| < 0.028)
      if (v_uv.y > 0.1972 && abs(v_uv.x - 0.5) < 0.032) {
        c.a *= 1.0 - smoothstep(0.1972, 0.1992, v_uv.y);
      }
      // 2) Trim pale/grey standing collar triangles tucked behind hair tips (outside neck, below jaw)
      if (v_uv.y > 0.186 && abs(v_uv.x - 0.5) > 0.030) {
        float luma = dot(c.rgb, vec3(0.299, 0.587, 0.114));
        float purpleTint = c.b - c.g;
        // Purple hair has low luma & cool purple tint; standing white/grey collar has higher luma & low purple tint
        if (purpleTint < 0.045) {
          c.a *= 1.0 - smoothstep(0.46, 0.62, luma);
        }
      }
    }
    // Subtle rosy cheek blush tint when teasing/scolding reaction is active (supports OL + all 3 Purple poses!)
    if (u_blush > 0.001) {
      vec2 lCheek = (v_uv - u_cheekL) / u_cheekRad;
      vec2 rCheek = (v_uv - u_cheekR) / u_cheekRad;
      float wL = exp(-0.5 * dot(lCheek, lCheek));
      float wR = exp(-0.5 * dot(rCheek, rCheek));
      float bw = clamp((wL + wR) * 0.42 * u_blush, 0.0, 0.45);
      // 淡绛红 (#EC7696) warm natural blush blend
      c.rgb = mix(c.rgb, vec3(0.925, 0.463, 0.588), bw);
    }
    // Subtle executive metallic sheen sweep on silver half-rim glasses as head turns
    if (abs(u_glassesGlint) > 0.001) {
      float diag = v_uv.x * 0.85 + v_uv.y * 0.45;
      float bandPos = 0.52 + u_glassesGlint * 0.38;
      float sheen = exp(-pow((diag - bandPos) / 0.11, 2.0)) * 0.34;
      c.rgb = clamp(c.rgb + vec3(0.94, 0.96, 1.0) * sheen, 0.0, 1.0);
    }
    float a = c.a * u_opacity;
    gl_FragColor = vec4(c.rgb * a, a);
  }
`;

const FS_LINE_SRC = `
  precision mediump float;
  uniform vec4 u_color;
  void main() {
    gl_FragColor = u_color;
  }
`;

function compileShader(type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    throw new Error(gl.getShaderInfoLog(s));
  }
  return s;
}

function createProgram(vs, fs) {
  const p = gl.createProgram();
  gl.attachShader(p, compileShader(gl.VERTEX_SHADER, vs));
  gl.attachShader(p, compileShader(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
    throw new Error(gl.getProgramInfoLog(p));
  }
  return p;
}

const FS_SHADOW_SRC = `
  precision mediump float;
  uniform vec4 u_color;
  varying vec2 v_uv;
  void main() {
    vec2 d = (v_uv - vec2(0.5)) * 2.0;
    float r2 = dot(d, d);
    float a = exp(-r2 * 2.6) * (1.0 - smoothstep(0.15, 1.0, sqrt(r2))) * u_color.a;
    gl_FragColor = vec4(u_color.rgb * a, a);
  }
`;

const texProg = createProgram(VS_SRC, FS_TEX_SRC);
const lineProg = createProgram(VS_SRC, FS_LINE_SRC);
const shadowProg = createProgram(VS_SRC, FS_SHADOW_SRC);

function buildGrid(cols, rows, uMin = 0, uMax = 1, vMin = 0, vMax = 1) {
  const numVerts = (cols + 1) * (rows + 1);
  const baseUV = new Float32Array(numVerts * 2);
  const posArr = new Float32Array(numVerts * 2);

  let idx = 0;
  for (let r = 0; r <= rows; r++) {
    const v = vMin + (r / rows) * (vMax - vMin);
    for (let c = 0; c <= cols; c++) {
      const u = uMin + (c / cols) * (uMax - uMin);
      baseUV[idx * 2] = u;
      baseUV[idx * 2 + 1] = v;
      idx++;
    }
  }

  const triIndices = [];
  const lineIndices = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i0 = r * (cols + 1) + c;
      const i1 = i0 + 1;
      const i2 = i0 + (cols + 1);
      const i3 = i2 + 1;
      triIndices.push(i0, i1, i2, i1, i3, i2);
      lineIndices.push(i0, i1, i0, i2, i1, i2);
      if (c === cols - 1) lineIndices.push(i1, i3);
      if (r === rows - 1) lineIndices.push(i2, i3);
    }
  }

  const uvBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, uvBuf);
  gl.bufferData(gl.ARRAY_BUFFER, baseUV, gl.STATIC_DRAW);

  const posBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
  gl.bufferData(gl.ARRAY_BUFFER, posArr, gl.DYNAMIC_DRAW);

  const triBuf = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triBuf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(triIndices), gl.STATIC_DRAW);

  const lineBuf = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, lineBuf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(lineIndices), gl.STATIC_DRAW);

  return {
    cols, rows, numVerts, baseUV, posArr,
    uvBuf, posBuf, triBuf, lineBuf,
    triCount: triIndices.length,
    lineCount: lineIndices.length
  };
}

function buildSubPartGrid(cols, rows, uvBounds) {
  const [uMin, vMin, uMax, vMax] = uvBounds;
  const numVerts = (cols + 1) * (rows + 1);
  const charUV = new Float32Array(numVerts * 2);
  const texUV = new Float32Array(numVerts * 2);
  const posArr = new Float32Array(numVerts * 2);

  let idx = 0;
  for (let r = 0; r <= rows; r++) {
    const ty = r / rows;
    const v = vMin + ty * (vMax - vMin);
    for (let c = 0; c <= cols; c++) {
      const tx = c / cols;
      const u = uMin + tx * (uMax - uMin);
      charUV[idx * 2] = u;
      charUV[idx * 2 + 1] = v;
      texUV[idx * 2] = tx;
      texUV[idx * 2 + 1] = ty;
      idx++;
    }
  }

  const triIndices = [];
  const lineIndices = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i0 = r * (cols + 1) + c;
      const i1 = i0 + 1;
      const i2 = i0 + (cols + 1);
      const i3 = i2 + 1;
      triIndices.push(i0, i1, i2, i1, i3, i2);
      lineIndices.push(i0, i1, i0, i2, i1, i2);
      if (c === cols - 1) lineIndices.push(i1, i3);
      if (r === rows - 1) lineIndices.push(i2, i3);
    }
  }

  const uvBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, uvBuf);
  gl.bufferData(gl.ARRAY_BUFFER, texUV, gl.STATIC_DRAW);

  const posBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
  gl.bufferData(gl.ARRAY_BUFFER, posArr, gl.DYNAMIC_DRAW);

  const triBuf = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triBuf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(triIndices), gl.STATIC_DRAW);

  const lineBuf = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, lineBuf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(lineIndices), gl.STATIC_DRAW);

  return {
    cols, rows, numVerts, baseUV: charUV, posArr, uvBounds,
    uvBuf, posBuf, triBuf, lineBuf,
    triCount: triIndices.length,
    lineCount: lineIndices.length
  };
}

// High-density Live2D ArtMeshes (extra dense for mouth lip/jaw deformation &保形 legs/heels)
const bodyMesh = buildGrid(36, 64, 0.16, 0.84, 0.16, 0.995);
const sittingBodyMesh = buildGrid(48, 72, 0.20, 0.96, 0.15, 0.98);
const sittingLegMesh = buildGrid(28, 44, 0.03, 0.53, 0.42, 0.84);
const _bSH = PURPLE_POSES.purple_sofa.head_uv_bounds;
const _bSM = PURPLE_POSES.purple_sofa.mouth_uv_bounds;
const _bKH = PURPLE_POSES.purple_kneel.head_uv_bounds;
const _bKM = PURPLE_POSES.purple_kneel.mouth_uv_bounds;
const _bFH = PURPLE_POSES.purple_floor.head_uv_bounds;
const _bFM = PURPLE_POSES.purple_floor.mouth_uv_bounds;
const _bFHand = PURPLE_POSES.purple_floor.hand_uv_bounds;
const _bFLeg = PURPLE_POSES.purple_floor.leg_fg_uv_bounds;
const purpleSofaBodyMesh = buildGrid(58, 72, 0.02, 0.99, 0.24, 0.94);
const purpleSofaHeadMesh = buildGrid(52, 58, _bSH[0], _bSH[2], _bSH[1], _bSH[3]);
const purpleSofaMouthMesh = buildGrid(28, 22, _bSM[0], _bSM[2], _bSM[1], _bSM[3]);
const purpleSofaFeetMesh = buildGrid(32, 32, 0.68, 0.985, 0.49, 0.75);
const purpleKneelMesh = buildGrid(54, 76, 0.07, 0.96, 0.14, 0.95);
const purpleKneelHeadMesh = buildGrid(52, 58, _bKH[0], _bKH[2], _bKH[1], _bKH[3]);
const purpleKneelMouthMesh = buildGrid(28, 22, _bKM[0], _bKM[2], _bKM[1], _bKM[3]);
const purpleFloorMesh = buildGrid(54, 76, 0.02, 0.98, 0.20, 0.94);
const purpleFloorLegMesh = buildGrid(32, 36, _bFLeg[0], _bFLeg[2], _bFLeg[1], _bFLeg[3]);
const purpleFloorHeadMesh = buildGrid(52, 58, _bFH[0], _bFH[2], _bFH[1], _bFH[3]);
const purpleFloorMouthMesh = buildGrid(28, 22, _bFM[0], _bFM[2], _bFM[1], _bFM[3]);
const purpleFloorHandMesh = buildGrid(24, 24, _bFHand[0], _bFHand[2], _bFHand[1], _bFHand[3]);
const headMesh = buildGrid(44, 52, 0.32, 0.68, 0.05, 0.26);
const mouthMesh = buildGrid(28, 22, 0.455, 0.545, 0.168, 0.193);
const shadowQuad = buildGrid(1, 1, 0, 1, 0, 1);

// Head v2 tight-cropped 2x-HD sub-meshes (WebGL2 Stencil Eyes + Eye Jelly Gloss + 3D Parallax Glasses)
const eyeLScleraMesh = buildSubPartGrid(12, 8, HEAD_V2.parts.eye_L_sclera.uv_bounds);
const eyeRScleraMesh = buildSubPartGrid(12, 8, HEAD_V2.parts.eye_R_sclera.uv_bounds);
const eyeLIrisMesh   = buildSubPartGrid(10, 10, HEAD_V2.parts.eye_L_iris.uv_bounds);
const eyeRIrisMesh   = buildSubPartGrid(10, 10, HEAD_V2.parts.eye_R_iris.uv_bounds);
const eyeLGlossMesh  = buildSubPartGrid(8, 8, HEAD_V2.parts.eye_L_gloss.uv_bounds);
const eyeRGlossMesh  = buildSubPartGrid(8, 8, HEAD_V2.parts.eye_R_gloss.uv_bounds);
const eyeLLashMesh   = buildSubPartGrid(14, 10, HEAD_V2.parts.eye_L_lash.uv_bounds);
const eyeRLashMesh   = buildSubPartGrid(14, 10, HEAD_V2.parts.eye_R_lash.uv_bounds);
const glassesMesh    = buildSubPartGrid(20, 10, HEAD_V2.parts.glasses.uv_bounds);

// Purple Poses Head v2 tight-cropped 2x-HD eye & zero-ghosting blink sub-meshes
const purpleEyeMeshes = {};
for (const pid of ["purple_sofa", "purple_kneel", "purple_floor"]) {
  const ep = PURPLE_POSES[pid].eyes_v2.parts;
  purpleEyeMeshes[pid] = {
    eyeLSclera: buildSubPartGrid(12, 8, ep.eye_L_sclera.uv_bounds),
    eyeRSclera: buildSubPartGrid(12, 8, ep.eye_R_sclera.uv_bounds),
    eyeLIris:   buildSubPartGrid(10, 10, ep.eye_L_iris.uv_bounds),
    eyeRIris:   buildSubPartGrid(10, 10, ep.eye_R_iris.uv_bounds),
    eyeLGloss:  buildSubPartGrid(8, 8, ep.eye_L_gloss.uv_bounds),
    eyeRGloss:  buildSubPartGrid(8, 8, ep.eye_R_gloss.uv_bounds),
    eyeLLash:   buildSubPartGrid(14, 10, ep.eye_L_lash.uv_bounds),
    eyeRLash:   buildSubPartGrid(14, 10, ep.eye_R_lash.uv_bounds),
    blink:      buildSubPartGrid(18, 12, ep.blink.uv_bounds)
  };
}

// Load textures
const textures = {};
let loadedCount = 0;

function loadTexture(key, dataUri) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      textures[key] = tex;
      loadedCount++;
      resolve();
    };
    img.src = dataUri;
  });
}

// Live2D parameter state & spring physics
const state = {
  // User controls
  pose: "crossed", // "crossed" | "standard" | "sitting" | "purple_sofa" | "purple_kneel" | "purple_floor"
  followMouse: true,
  autoIdle: true,
  voiceEnabled: true,
  showMesh: false,
  explodeTarget: 0,
  explode: 0,
  physicsScale: 1.0,

  // Camera
  zoomTarget: 1.0,
  zoom: 1.0,
  panXTarget: 0,
  panYTarget: 0,
  panX: 0,
  panY: 0,
  isDragging: false,
  dragStartX: 0,
  dragStartY: 0,
  dragPanX0: 0,
  dragPanY0: 0,

  // Mouse normalized [-1, 1]
  mouseX: 0,
  mouseY: 0,

  // Manual override when followMouse is false
  manualAngleX: 0,
  manualAngleY: 0,
  manualAngleZ: 0,
  manualBlink: 0,
  manualMouth: 0,
  manualFoot: 0,

  // Smoothed Live2D parameters
  angleX: 0,   // [-30, 30]
  angleY: 0,   // [-30, 30]
  angleZ: 0,   // [-20, 20]
  breath: 0,   // [0, 1]
  blink: 0,    // [0, 1]
  mouth: 0,    // [0, 1]
  mouthForm: 0,// [-1, 1] vowel width (O/U narrow <-> A/E wide)
  footTap: 0,  // [0, 1] right stiletto heel tap / toe lift
  weightShift: 0, // [-1, 1] natural hip & leg balance sway

  // Auto blink scheduler
  nextBlinkAt: 2.2,
  blinkAnimT: -1,

  // Auto occasional heel-tap scheduler
  nextFootTapAt: 4.5,
  footTapAnimT: -1,
  footTapDouble: false,

  // Speaking lip-sync timeline (driven by real text syllables!)
  speechTimeline: [],  // [{start, end, open, form}]
  speechStartT: -10,
  speechTotalDur: 0,
  speechText: "",

  // Unified reaction expression channels (zero ghosting, pure mesh deformation!)
  exprType: "none",     // "none" | "head" | "glasses" | "earring" | "face" | "collarbone" | "armpit" | "bust" | "hand" | "waist" | "hip" | "navel" | "groin" | "thigh" | "calf" | "foot"
  exprSide: 1,
  exprStartT: -10,
  exprDur: 3.6,
  blush: 0,
  scoldSquint: 0,       // bust: sultry scolding squint
  surpriseWide: 0,      // thigh/navel/groin: startled wide-eye + raised brows
  smirkBrow: 0,         // calf/glasses/hand: asymmetric teasing brow + faint smile
  coolGlance: 0,        // foot: aloof downward stiletto gaze
  poutAnnoy: 0,         // head/face/armpit: annoyed furrow

  // Dedicated soft-body & limb reaction springs
  bustY: 0, bustVY: 0,
  bustX: 0, bustVX: 0,
  hipRecoil: 0, hipRecoilV: 0,
  calfSway: 0, calfSwayV: 0,
  armpitShrug: 0, armpitShrugV: 0,
  navelTuck: 0, navelTuckV: 0,
  handFlinch: 0, handFlinchV: 0,
  glassesGlintT: -10,
  showZones: false,
  headDodgeX: 0, headDodgeVX: 0,
  headDodgeY: 0, headDodgeVY: 0,
  earringX: 0, earringVX: 0,

  // Glance down reaction when heels are clicked
  glanceDownUntil: 0,

  // 2nd-order spring physics (two-stage hair pendulum sway & soft torso bounce)
  hairX: 0, hairVX: 0,
  hairTipX: 0, hairTipVX: 0,
  hairY: 0, hairVY: 0,
  hairBreezePhase: 0,
  danglePhase: 0,
  bounceX: 0, bounceVX: 0,
  bounceY: 0, bounceVY: 0,
  prevAngleX: 0,
  prevAngleY: 0,
  prevAngleZ: 0,

  // Real independent eye gaze tracking + Eye Jelly specular physics + micro-saccades
  gazeX: 0, gazeY: 0,
  prevGazeX: 0, prevGazeY: 0,
  manualGazeX: null, manualGazeY: null,
  eyeJellyX: 0, eyeJellyVX: 0,
  eyeJellyY: 0, eyeJellyVY: 0,
  saccNextT: 1.8,
  saccTargetX: 0, saccTargetY: 0,
  saccX: 0, saccY: 0,
  pupilPulse: 0, pupilVel: 0,

  // Executive idle narrative micro-beat director (4 Kim Mijung beats, auto-yields when speaking/reacting)
  idleBeat: null,
  nextBeatT: 6.5,
  idleBrowLift: 0,
  lastPointerMoveT: -10
};

function gaussian(dx, dy, sx, sy) {
  return Math.exp(-0.5 * ((dx * dx) / (sx * sx) + (dy * dy) / (sy * sy)));
}

function smoothstep(edge0, edge1, x) {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

// Unified Body -> Neck -> Head Forward Kinematics (shared by body mesh & head pivot -> ZERO neck sliding!)
function evalStandingNeckDelta(ax, ay, az, br, ws) {
  // Subtle natural hip-to-neck arc only (no artificial horizontal rail translation!)
  const swayAngle = ax * 0.012 + az * 0.095 + ws * 0.014;
  const pivotY = 0.45;
  const neckY = 0.202 - 0.5; // -0.298
  const ry0 = neckY - pivotY; // -0.748
  const dx = -ry0 * Math.sin(swayAngle);
  const dy = ry0 * (Math.cos(swayAngle) - 1.0) - br * 0.0028 + Math.abs(ws) * 0.0018;
  // Tiny natural neck lean under head roll (anchored at collarbone v=0.255 -> top v=0.202)
  const neckBendX = Math.sin(az * 0.24) * 0.052 + ax * 0.0022;
  return { x: dx + neckBendX, y: dy, swayAngle, neckBendX };
}

function evalSittingNeckDelta(ax, ay, az, br) {
  // Seated torso stays anchored against executive chair; neck pivots gently from collarbone (v=0.262 -> v=0.2388)
  const neckBendX = Math.sin(az * 0.22) * 0.042 + ax * 0.0020;
  const neckBendY = -br * 0.0022 + Math.max(0, ay) * 0.0022;
  return { x: neckBendX, y: neckBendY, neckBendX };
}

// Deform Body ArtMesh (normalized character coords — includes live hip weight shift & stiletto heel tap!)
function updateBodyMesh(explodeX = 0) {
  const ax = state.angleX / 30.0; // -1..1
  const ay = state.angleY / 30.0;
  const az = state.angleZ * (Math.PI / 180.0);
  const br = state.breath;
  const bx = state.bounceX * state.physicsScale;
  const by = state.bounceY * state.physicsScale;
  const ft = state.footTap;         // 0..1 right heel tap / toe lift
  const ws = state.weightShift;     // -1..1 hip/leg stance weight transfer
  const neckFK = evalStandingNeckDelta(ax, ay, az, br, ws);

  const uv = bodyMesh.baseUV;
  const pos = bodyMesh.posArr;

  for (let i = 0; i < bodyMesh.numVerts; i++) {
    const u = uv[i * 2];
    const v = uv[i * 2 + 1];

    let x = (u - 0.5) * ASPECT;
    let y = v - 0.5;

    // 1. Dynamic stance weight shift (hips & torso glide gently while feet react organically!)
    const hipBand = gaussian(u - 0.5, v - 0.50, 0.25, 0.16);
    const upperToHip = smoothstep(0.92, 0.30, v);
    const swayAngle = neckFK.swayAngle;
    const pivotY = 0.45;
    const rx0 = x;
    const ry0 = y - pivotY;
    const cs = Math.cos(swayAngle * upperToHip);
    const sn = Math.sin(swayAngle * upperToHip);
    x = rx0 * cs - ry0 * sn;
    y = rx0 * sn + ry0 * cs + pivotY;

    // Subtle lateral hip shift + knee elasticity + thigh/calf click springs
    const hipPulse = state.hipRecoil * state.physicsScale;
    const calfPulse = state.calfSway * state.physicsScale;
    x += (ws * 0.0065 + hipPulse * 0.0075) * hipBand;
    // Startled thigh/skirt-slit recoil: brief subtle inward/upward shiver across high-slit hips & upper thighs
    const thighBand = gaussian(u - 0.5, v - 0.55, 0.22, 0.11);
    x += (u - 0.5) * ASPECT * (-hipPulse * 0.042) * thighBand;
    y -= Math.abs(hipPulse) * 0.0055 * thighBand;
    y += Math.abs(ws) * 0.0020 * smoothstep(0.95, 0.50, v);

    // Subtle calf poise sway when black-stocking calves are tapped
    const calfBand = smoothstep(0.64, 0.74, v) * smoothstep(0.92, 0.84, v);
    x += calfPulse * 0.0095 * calfBand;
    y -= Math.abs(calfPulse) * 0.0030 * calfBand;

    // Subtle ticklish abdominal tuck on navel tap & crossed-arm flinch on hand tap
    const navT = state.navelTuck * state.physicsScale;
    if (Math.abs(navT) > 0.001) {
      const navW = gaussian(u - 0.50, v - 0.44, 0.095, 0.055);
      x += (u - 0.50) * ASPECT * (-navT * 0.065) * navW;
      y -= navT * 0.0065 * navW;
    }
    const hFl = state.handFlinch * state.physicsScale;
    if (Math.abs(hFl) > 0.001) {
      if (state.pose === "crossed") {
        const armW = gaussian(u - 0.50, v - 0.368, 0.165, 0.036);
        y -= hFl * 0.0075 * armW;
        x += (u - 0.50) * ASPECT * (-hFl * 0.045) * armW;
      } else if (state.pose === "standard") {
        const lHandW = gaussian(u - 0.275, v - 0.495, 0.065, 0.085);
        const rHandW = gaussian(u - 0.725, v - 0.495, 0.065, 0.085);
        x += hFl * 0.0085 * (lHandW - rHandW);
        y -= hFl * 0.0075 * (lHandW + rHandW);
      }
    }

    // Subtle vertical nod breathing on upper torso (NO artificial sideways rail translation!)
    const upperWeight = smoothstep(0.58, 0.20, v);
    y += ay * 0.0025 * upperWeight;

    // 2. Natural breathing (chest & shoulders softly rise and expand; enhanced lift on crossed-arms pose)
    const chestW = gaussian(u - 0.5, v - 0.305, 0.135, 0.078);
    const shoulderW = smoothstep(0.42, 0.22, v) * smoothstep(0.16, 0.23, v);
    const breathAmp = state.pose === "crossed" ? 1.25 : 1.0;
    y -= br * (0.0055 * chestW * breathAmp + 0.0026 * shoulderW);
    x += (u - 0.5) * ASPECT * br * 0.024 * chestW * breathAmp;

    // 3. Soft secondary spring bounce on bust/upper torso (including click-triggered bust wobble!)
    const bustL = gaussian(u - 0.435, v - 0.305, 0.068, 0.044);
    const bustR = gaussian(u - 0.565, v - 0.305, 0.068, 0.044);
    const bustW = Math.min(1.0, (bustL + bustR) * 1.15);
    const softW = gaussian(u - 0.5, v - 0.312, 0.125, 0.055);
    // Dedicated bust bounce moves softly up/down and slightly inward/outward with volume conservation
    const bY = state.bustY * state.physicsScale;
    const bX = state.bustX * state.physicsScale;
    x += bx * 0.011 * softW + bX * 0.014 * bustW + (u - 0.5) * ASPECT * (-bY * 0.18) * bustW;
    y += by * 0.014 * softW + bY * 0.022 * bustW;

    // 4. Gentle arm breathing swing ONLY for standard A-pose
    if (state.pose === "standard") {
      const leftArmW = smoothstep(0.36, 0.27, u) * smoothstep(0.24, 0.33, v) * smoothstep(0.62, 0.52, v);
      const rightArmW = smoothstep(0.64, 0.73, u) * smoothstep(0.24, 0.33, v) * smoothstep(0.62, 0.52, v);
      if (leftArmW > 0.001) {
        const a = (br - 0.5) * 0.032 - bx * 0.06;
        const sx = (0.35 - 0.5) * ASPECT;
        const sy = 0.27 - 0.5;
        const dx = x - sx, dy = y - sy;
        x = sx + dx * Math.cos(a * leftArmW) - dy * Math.sin(a * leftArmW);
        y = sy + dx * Math.sin(a * leftArmW) + dy * Math.cos(a * leftArmW);
      }
      if (rightArmW > 0.001) {
        const a = -(br - 0.5) * 0.032 - bx * 0.06;
        const sx = (0.65 - 0.5) * ASPECT;
        const sy = 0.27 - 0.5;
        const dx = x - sx, dy = y - sy;
        x = sx + dx * Math.cos(a * rightArmW) - dy * Math.sin(a * rightArmW);
        y = sy + dx * Math.sin(a * rightArmW) + dy * Math.cos(a * rightArmW);
      }
    }

    // 5. Grounded standing legs (no artificial foot-tap distortion; keep subtle natural stance weight-shift poise)
    const rightLegSide = smoothstep(0.495, 0.545, u);
    const leftLegSide = smoothstep(0.505, 0.455, u);

    if (rightLegSide > 0.001 && v > 0.66) {
      const rShinW = smoothstep(0.68, 0.88, v) * smoothstep(0.95, 0.89, v) * rightLegSide;
      x += ws * 0.003 * rShinW;
    }

    // Left supporting leg (screen-left): grounded firmly, micro knee tension only
    if (leftLegSide > 0.001 && v > 0.66) {
      const leftCalfW = smoothstep(0.70, 0.88, v) * smoothstep(0.95, 0.89, v) * leftLegSide;
      x += ws * 0.003 * leftCalfW;
    }

    // 6. Neck cylinder bends smoothly from anchored collarbone (v=0.252 -> 0%) to neck top (v=0.202 -> 100%)
    // Matches evalStandingNeckDelta() 1:1 so neck NEVER translates like a slider or detaches from chin!
    const neckCol = smoothstep(0.068, 0.032, Math.abs(u - 0.5));
    const neckGrad = smoothstep(0.252, 0.202, v) * neckCol;
    x += neckFK.neckBendX * neckGrad;

    // Exploded view offset
    x += explodeX;

    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }

  gl.bindBuffer(gl.ARRAY_BUFFER, bodyMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

// Deform Sitting Body ArtMesh (chair & rear supporting leg stay 100% rock-solid grounded;
// torso breathes/bounces; thigh recoils; foreground knee-down leg animates on its own layer!)
function updateSittingBodyMesh(explodeX = 0) {
  const ax = state.angleX / 30.0;
  const ay = state.angleY / 30.0;
  const az = state.angleZ * (Math.PI / 180.0);
  const br = state.breath;
  const bx = state.bounceX * state.physicsScale;
  const by = state.bounceY * state.physicsScale;
  const hipPulse = state.hipRecoil * state.physicsScale;
  const bY = state.bustY * state.physicsScale;
  const bX = state.bustX * state.physicsScale;
  const sitNeckFK = evalSittingNeckDelta(ax, ay, az, br);

  const uv = sittingBodyMesh.baseUV;
  const pos = sittingBodyMesh.posArr;

  for (let i = 0; i < sittingBodyMesh.numVerts; i++) {
    const u = uv[i * 2];
    const v = uv[i * 2 + 1];

    let x = (u - 0.5) * ASPECT;
    let y = v - 0.5;

    // 1. Seated upper torso & blouse breathing (chair backrest stays rock-solid!)
    const torsoMask = gaussian(u - 0.645, v - 0.330, 0.125, 0.072);
    const chestW = gaussian(u - 0.640, v - 0.332, 0.115, 0.062);
    const bustL = gaussian(u - 0.580, v - 0.330, 0.058, 0.042);
    const bustR = gaussian(u - 0.700, v - 0.330, 0.058, 0.042);
    const bustW = Math.min(1.0, (bustL + bustR) * 1.15);

    y -= br * (0.0048 * chestW + 0.0018 * torsoMask);
    x += (u - 0.640) * ASPECT * br * 0.022 * chestW;

    // Unified Neck FK: collarbone (v=0.268) stays 100% anchored; neck top bends smoothly to match head pivot 1:1!
    const neckCol = smoothstep(0.056, 0.024, Math.abs(u - SITTING_PIVOT_U));
    const neckGrad = neckCol * smoothstep(0.268, SITTING_PIVOT_V - 0.010, v);
    x += sitNeckFK.neckBendX * neckGrad;
    y += (ay * 0.0022 * neckGrad + ay * 0.0014 * torsoMask);

    // 2. Click-triggered soft bust spring bounce
    x += bx * 0.009 * chestW + bX * 0.013 * bustW + (u - 0.640) * ASPECT * (-bY * 0.16) * bustW;
    y += by * 0.011 * chestW + bY * 0.020 * bustW;

    // 3. Crossed upper thigh & high-slit skirt recoil when tapped (strictly inside thigh/skirt, zero chair distortion)
    const thighW = gaussian(u - 0.545, v - 0.495, 0.145, 0.072);
    if (thighW > 0.002) {
      x += hipPulse * 0.0065 * thighW;
      y -= Math.abs(hipPulse) * 0.0048 * thighW;
    }

    x += explodeX;
    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }

  gl.bindBuffer(gl.ARRAY_BUFFER, sittingBodyMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

// Deform Foreground Crossed Lower Leg ArtMesh (ENTIRE shin + calf + ankle + giant red-sole stiletto
// swings as ONE unified straight anatomical limb directly around the real knee joint!)
function updateSittingLegMesh(explodeX = 0) {
  const ft = state.footTap;
  const hipPulse = state.hipRecoil * state.physicsScale;
  const calfPulse = state.calfSway * state.physicsScale;
  const idleDangle = state.autoIdle ? Math.sin(state.danglePhase * 1.38) * 0.022 * state.physicsScale : 0;

  const kneeX = (SITTING_KNEE_U - 0.5) * ASPECT;
  const kneeY = SITTING_KNEE_V - 0.5;
  const ankleX = (0.225 - 0.5) * ASPECT;
  const ankleY = 0.715 - 0.5;
  const shoeCenterX = (0.175 - 0.5) * ASPECT;
  const shoeCenterY = 0.762 - 0.5;

  // Match thigh recoil right at the knee joint so thigh & knee stay 100% glued together
  const kneeThighW = gaussian(SITTING_KNEE_U - 0.545, SITTING_KNEE_V - 0.495, 0.145, 0.072);
  const kneeShiftX = hipPulse * 0.0065 * kneeThighW;
  const kneeShiftY = -Math.abs(hipPulse) * 0.0048 * kneeThighW;

  // Positive CW angle (in Y-down space) lifts the ENTIRE left-side lower leg & red-sole stiletto UP-OUTWARD from the knee!
  const kneeAngle = idleDangle + ft * 0.115 + calfPulse * 0.062;
  const ankleFlick = ft * 0.025 + calfPulse * 0.015;

  const uv = sittingLegMesh.baseUV;
  const pos = sittingLegMesh.posArr;

  for (let i = 0; i < sittingLegMesh.numVerts; i++) {
    const u = uv[i * 2];
    const v = uv[i * 2 + 1];

    let x = (u - 0.5) * ASPECT;
    let y = v - 0.5;

    // 1. Subtle secondary ankle/toe flick strictly on the red-sole stiletto (before whole-knee rotation)
    const shoeW = smoothstep(0.695, 0.735, v);
    if (shoeW > 0.001) {
      const aT = ankleFlick * shoeW;
      const cA = Math.cos(aT), sA = Math.sin(aT);
      const dxA = x - ankleX, dyA = y - ankleY;
      x = ankleX + dxA * cA - dyA * sA;
      y = ankleY + dxA * sA + dyA * cA;
      if (ft > 0.001) {
        // Subtle 3D forward perspective pop as stiletto kicks toward viewer
        const shoeScale = 1.0 + ft * 0.032 * shoeW;
        x = shoeCenterX + (x - shoeCenterX) * shoeScale;
        y = shoeCenterY + (y - shoeCenterY) * shoeScale;
      }
    }

    // 2. TRUE RIGID WHOLE-SHIN KNEE ROTATION: 100% uniform below kneecap (v >= 0.478) -> ZERO mid-calf bend!
    const kneeW = smoothstep(0.432, 0.478, v);
    const theta = kneeAngle * kneeW;
    const cK = Math.cos(theta), sK = Math.sin(theta);
    const dxK = x - kneeX, dyK = y - kneeY;
    x = kneeX + dxK * cK - dyK * sK;
    y = kneeY + dxK * sK + dyK * cK;

    x += kneeShiftX + explodeX;
    y += kneeShiftY;

    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }

  gl.bindBuffer(gl.ARRAY_BUFFER, sittingLegMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

function isPurplePose(pose = state.pose) {
  return pose === "purple_sofa" || pose === "purple_kneel" || pose === "purple_floor";
}

function hasPoseFootAction(pose = state.pose) {
  return pose === "sitting" || isPurplePose(pose);
}

function getActiveAspect(pose = state.pose) {
  return pose === "purple_sofa" ? PURPLE_POSES.purple_sofa.aspect : ASPECT;
}

function evalPurpleNeckDelta(ax, ay, az, br) {
  const axN = Math.max(-1.0, Math.min(1.0, ax / 30.0));
  const ayN = Math.max(-1.0, Math.min(1.0, ay / 30.0));
  const azRad = az * (Math.PI / 180.0);
  // Subtle natural neck-column lean anchored at collarbone (1:1 shared with head pivot -> ZERO chin slip!)
  const neckBendX = Math.sin(azRad * 0.18) * 0.028 + axN * 0.0018;
  const neckBendY = Math.max(-0.0012, ayN * 0.0022) - br * 0.0022;
  return { x: neckBendX, y: neckBendY };
}

// Independent Head+Hair+Earrings+Eyes Mesh Pipeline for #08 Purple Poses!
// Matches OL Head v2 flagship quality:
//   - 100% rigid-body whole-head rotation around neck pivot synced 1:1 with Body->Neck FK
//   - 3D spherical/cylindrical head-turn depth parallax + chinAnchor lock
//   - 5 zero-ghosting pure-mesh facial expressions + idle brow lift (tilted face-local coords!)
//   - Independent silver tassel earring low-damping pendulum physics (using earring_L/R_uv!)
//   - Length-preserving circular-arc pendulum hair physics
//   - Zero-overlap outer-rim-locked anatomical mouth & lower-jaw hinge
function preparePurpleHeadContext(cfg, opts, explodeX = 0, explodeY = 0) {
  const {
    ax, ay, az, br, hx, hTipX, hy, breezeL, breezeR, blink, mouth, mouthForm,
    earringX = 0,
    scoldSquint = 0, surpriseWide = 0, smirkBrow = 0, coolGlance = 0, poutAnnoy = 0, idleBrowLift = 0,
    maxRightHairOut = 0.110, maxRightHairIn = 0.048, rollZDeg = 7.2, rollXDeg = 1.4,
    isMouthPatch = false, isEyePart = false, skipEyeExpr = false
  } = opts;
  const aspect = cfg.aspect;
  const axN = Math.max(-1.0, Math.min(1.0, ax / 30.0));
  const ayN = Math.max(-1.0, Math.min(1.0, ay / 30.0));
  const azN = Math.max(-1.0, Math.min(1.0, az / 20.0));
  const neckFK = evalPurpleNeckDelta(ax, ay, az, br);

  const nu = cfg.neck_uv[0], nv = cfg.neck_uv[1];
  const fu = cfg.face_uv[0], fv = cfg.face_uv[1];
  const mu = cfg.mouth_uv[0], mv = cfg.mouth_uv[1];
  const mLipTop = cfg.mouth_lip_top_dy || -0.0032;
  const jawDropScale = cfg.jaw_drop_scale || 0.0046;
  const tilt = cfg.head_tilt_rad || 0.0;
  const cT = Math.cos(tilt), sT = Math.sin(tilt);

  const pxN = (nu - 0.5) * aspect;
  const pyN = nv - 0.5;
  const rot = (azN * rollZDeg + axN * rollXDeg) * Math.PI / 180.0;
  const cr = Math.cos(rot), sr = Math.sin(rot);

  const pLx = (cfg.hair_L_pivot_uv[0] - 0.5) * aspect;
  const pLy = cfg.hair_L_pivot_uv[1] - 0.5;
  const pRx = (cfg.hair_R_pivot_uv[0] - 0.5) * aspect;
  const pRy = cfg.hair_R_pivot_uv[1] - 0.5;

  // Silver tassel earring pivot points (stud sits ~0.018 above earring center along face-up axis)
  const earStudUp = 0.018;
  const eStudLx = ((cfg.earring_L_uv[0] - 0.5) * aspect) + earStudUp * sT;
  const eStudLy = (cfg.earring_L_uv[1] - 0.5) - earStudUp * cT;
  const eStudRx = ((cfg.earring_R_uv[0] - 0.5) * aspect) + earStudUp * sT;
  const eStudRy = (cfg.earring_R_uv[1] - 0.5) - earStudUp * cT;

  const softClampAsym = (val, negLim, posLim) => {
    if (val >= 0) return posLim * Math.tanh(val / Math.max(0.0005, posLim));
    return -negLim * Math.tanh(-val / Math.max(0.0005, negLim));
  };

  const angMidL = softClampAsym(hx * 0.085 + breezeL * 0.018, 0.110, 0.045);
  const angTipL = softClampAsym(hTipX * 0.105 + breezeL * 0.024, 0.138, 0.055);
  const angMidR = softClampAsym(hx * 0.085 + breezeR * 0.018, maxRightHairIn, maxRightHairOut);
  const angTipR = softClampAsym(hTipX * 0.105 + breezeR * 0.024, maxRightHairIn * 1.15, maxRightHairOut * 1.22);

  // Face-local coordinates of eye L & R (for tilted pure-mesh expressions)
  const toFaceLocal = (uPt, vPt) => {
    const dx = (uPt - fu) * aspect, dy = vPt - fv;
    return [dx * cT + dy * sT, -dx * sT + dy * cT];
  };
  const eyeL_loc = toFaceLocal(cfg.eye_L_uv[0], cfg.eye_L_uv[1]);
  const eyeR_loc = toFaceLocal(cfg.eye_R_uv[0], cfg.eye_R_uv[1]);
  const mouth_loc = toFaceLocal(mu, mv);
  const exprScale = cfg.face_ry / 0.056;

  return {
    cfg, aspect, axN, ayN, azN, neckFK,
    fu, fv, mu, mv, mLipTop, jawDropScale, cT, sT,
    pxN, pyN, cr, sr,
    pLx, pLy, pRx, pRy,
    eStudLx, eStudLy, eStudRx, eStudRy, earringX,
    angMidL, angTipL, angMidR, angTipR, hy,
    blink, mouth, mouthForm,
    scoldSquint, surpriseWide, smirkBrow, coolGlance, poutAnnoy, idleBrowLift,
    eyeL_loc, eyeR_loc, mouth_loc, exprScale,
    isMouthPatch, isEyePart, skipEyeExpr,
    explodeX, explodeY
  };
}

function computePurpleHeadVertex(u, v, ctx) {
  const {
    cfg, aspect, axN, ayN, neckFK,
    fu, fv, mu, mv, mLipTop, jawDropScale, cT, sT,
    pxN, pyN, cr, sr,
    pLx, pLy, pRx, pRy,
    eStudLx, eStudLy, eStudRx, eStudRy, earringX,
    angMidL, angTipL, angMidR, angTipR, hy,
    mouth, mouthForm,
    scoldSquint, surpriseWide, smirkBrow, coolGlance, poutAnnoy, idleBrowLift,
    eyeL_loc, eyeR_loc, mouth_loc, exprScale,
    isMouthPatch, isEyePart, skipEyeExpr,
    explodeX, explodeY
  } = ctx;

  let x = (u - 0.5) * aspect;
  let y = v - 0.5;

  // Upright face-local coordinates (lx = across face, ly = top-to-chin)
  const dxF = (u - fu) * aspect;
  const dyF = v - fv;
  const lx = dxF * cT + dyF * sT;
  const ly = -dxF * sT + dyF * cT;

  // Upright mouth-local coordinates
  const mdx = (u - mu) * aspect;
  const mdy = v - mv;
  const mlx = mdx * cT + mdy * sT;
  const mly = -mdx * sT + mdy * cT;

  // Strict anatomical face + jaw shield
  const faceR = Math.hypot(lx / cfg.face_rx, ly / cfg.face_ry);
  const inFace = 1.0 - smoothstep(0.86, 1.15, faceR);
  const outsideFace = 1.0 - inFace;

  // 0. Zero-Overlap Outer-Rim-Locked Anatomical Mouth & Lower-Jaw Hinge System!
  const jawHoriz = Math.exp(-0.5 * Math.pow(mlx / (cfg.face_rx * 0.88), 2));
  const jawVert = smoothstep(0.003, 0.011, mly) * smoothstep(0.044, 0.024, mly);
  const jawW = jawHoriz * jawVert;
  let headDMly = mouth * jawDropScale * jawW;

  const closedAmt = 1.0 - smoothstep(0.0, 0.14, mouth);
  const upperPressW = Math.exp(-0.5 * (Math.pow(mlx / 0.014, 2) + Math.pow((mly + 0.0025) / 0.0030, 2)));
  const lowerPressW = Math.exp(-0.5 * (Math.pow(mlx / 0.014, 2) + Math.pow((mly - 0.0032) / 0.0035, 2)));
  headDMly += closedAmt * (0.0007 * upperPressW - 0.0009 * lowerPressW);

  const cheekW = Math.exp(-0.5 * (Math.pow(mlx / (cfg.face_rx * 0.72), 2) + Math.pow((mly - 0.003) / 0.016, 2)));
  const headDMlx = mlx * (mouthForm * 0.065 * mouth * cheekW - mouth * 0.022 * jawW);

  if (isMouthPatch) {
    const rimRx = cfg.mouth_rim_rx || 0.028;
    const rimRy = cfg.mouth_rim_ry || 0.018;
    const rRim = Math.hypot(mlx / rimRx, mly / rimRy);
    const innerW = 1.0 - smoothstep(0.72, 1.02, rRim);

    const openScaleY = 0.56 + mouth * 0.58;
    const widthScaleX = 1.0 + mouthForm * 0.14 * Math.min(1.0, mouth * 1.35);
    const lipDMlx = mlx * (widthScaleX - 1.0);
    let lipDMly;
    if (mly >= mLipTop) {
      lipDMly = (mLipTop + (mly - mLipTop) * openScaleY) - mly;
    } else {
      lipDMly = (mLipTop + (mly - mLipTop) * (0.97 + mouth * 0.05) - mouth * 0.0005) - mly;
    }

    const dMlx = headDMlx * (1.0 - innerW) + lipDMlx * innerW;
    const dMly = headDMly * (1.0 - innerW) + lipDMly * innerW;
    x += dMlx * cT - dMly * sT;
    y += dMlx * sT + dMly * cT;
  } else {
    x += headDMlx * cT - headDMly * sT;
    y += headDMlx * sT + headDMly * cT;
  }

  // 1. Five Zero-Ghosting Pure-Mesh Facial Expressions + Idle Brow Lift (skipped for rigid iris/gloss!)
  if (!isMouthPatch && !skipEyeExpr) {
    let eDly = 0;
    const eLx = eyeL_loc[0], eLy = eyeL_loc[1];
    const eRx = eyeR_loc[0], eRy = eyeR_loc[1];
    const s = exprScale;
    const g2 = (dx, dy, sx, sy) => Math.exp(-0.5 * ((dx / sx) ** 2 + (dy / sy) ** 2));

    if (Math.abs(idleBrowLift) > 0.001) {
      const lB = g2(lx - eLx, ly - (eLy - 0.019 * s), 0.022 * s, 0.0075 * s);
      const rB = g2(lx - eRx, ly - (eRy - 0.019 * s), 0.022 * s, 0.0075 * s);
      eDly -= idleBrowLift * (0.0022 * lB + 0.0011 * rB) * s;
    }
    if (scoldSquint > 0.001) {
      const lUp = g2(lx - eLx, ly - (eLy - 0.005 * s), 0.022 * s, 0.0068 * s);
      const rUp = g2(lx - eRx, ly - (eRy - 0.005 * s), 0.022 * s, 0.0068 * s);
      const lLo = g2(lx - eLx, ly - (eLy + 0.006 * s), 0.020 * s, 0.0055 * s);
      const rLo = g2(lx - eRx, ly - (eRy + 0.006 * s), 0.020 * s, 0.0055 * s);
      const lBi = g2(lx - (eLx + 0.009 * s), ly - (eLy - 0.018 * s), 0.016 * s, 0.007 * s);
      const rBi = g2(lx - (eRx - 0.009 * s), ly - (eRy - 0.018 * s), 0.016 * s, 0.007 * s);
      eDly += scoldSquint * (0.0013 * (lUp + rUp) - 0.0007 * (lLo + rLo) + 0.0020 * (lBi + rBi)) * s;
    }
    if (surpriseWide > 0.001) {
      const lUp = g2(lx - eLx, ly - (eLy - 0.005 * s), 0.021 * s, 0.0062 * s);
      const rUp = g2(lx - eRx, ly - (eRy - 0.005 * s), 0.021 * s, 0.0062 * s);
      const lB  = g2(lx - eLx, ly - (eLy - 0.019 * s), 0.024 * s, 0.0075 * s);
      const rB  = g2(lx - eRx, ly - (eRy - 0.019 * s), 0.024 * s, 0.0075 * s);
      eDly -= surpriseWide * (0.0014 * (lUp + rUp) + 0.0028 * (lB + rB)) * s;
    }
    if (smirkBrow > 0.001) {
      const lBo = g2(lx - (eLx - 0.008 * s), ly - (eLy - 0.019 * s), 0.022 * s, 0.0075 * s);
      const rBi = g2(lx - (eRx - 0.006 * s), ly - (eRy - 0.018 * s), 0.020 * s, 0.0070 * s);
      const lLo = g2(lx - eLx, ly - (eLy + 0.006 * s), 0.019 * s, 0.0055 * s);
      const rLo = g2(lx - eRx, ly - (eRy + 0.006 * s), 0.019 * s, 0.0055 * s);
      const lC  = g2(lx - (mouth_loc[0] - 0.014 * s), ly - mouth_loc[1], 0.013 * s, 0.006 * s);
      const rC  = g2(lx - (mouth_loc[0] + 0.014 * s), ly - mouth_loc[1], 0.013 * s, 0.006 * s);
      eDly += smirkBrow * (-0.0028 * lBo + 0.0014 * rBi - 0.0007 * (lLo + rLo) - 0.0014 * (lC + rC * 0.65)) * s;
    }
    if (coolGlance > 0.001) {
      const lUp = g2(lx - eLx, ly - (eLy - 0.005 * s), 0.022 * s, 0.0065 * s);
      const rUp = g2(lx - eRx, ly - (eRy - 0.005 * s), 0.022 * s, 0.0065 * s);
      const lB  = g2(lx - eLx, ly - (eLy - 0.018 * s), 0.022 * s, 0.0070 * s);
      const rB  = g2(lx - eRx, ly - (eRy - 0.018 * s), 0.022 * s, 0.0070 * s);
      eDly += coolGlance * (0.0011 * (lUp + rUp) + 0.0014 * (lB + rB)) * s;
    }
    if (poutAnnoy > 0.001) {
      const lBi = g2(lx - (eLx + 0.009 * s), ly - (eLy - 0.018 * s), 0.016 * s, 0.0070 * s);
      const rBi = g2(lx - (eRx - 0.009 * s), ly - (eRy - 0.018 * s), 0.016 * s, 0.0070 * s);
      const lBo = g2(lx - (eLx - 0.012 * s), ly - (eLy - 0.020 * s), 0.016 * s, 0.0070 * s);
      const rBo = g2(lx - (eRx + 0.012 * s), ly - (eRy - 0.020 * s), 0.016 * s, 0.0070 * s);
      const lLo = g2(lx - eLx, ly - (eLy + 0.006 * s), 0.018 * s, 0.0055 * s);
      const rLo = g2(lx - eRx, ly - (eRy + 0.006 * s), 0.018 * s, 0.0055 * s);
      eDly += poutAnnoy * (0.0022 * (lBi + rBi) - 0.0012 * (lBo + rBo) - 0.0007 * (lLo + rLo)) * s;
    }
    if (Math.abs(eDly) > 1e-6) {
      x += -eDly * sT;
      y += eDly * cT;
    }
  }

  // 2. Proportion-Preserving Flat-Top 3D Head-Turn Parallax (locks brow-eye-nose-mouth spacing -> ZERO long-face / shear!)
  const axS = Math.tanh(axN * 0.90);
  const ayS = ayN < 0 ? (Math.tanh(ayN * 0.85) * 0.76) : (Math.tanh(ayN * 0.85) * 0.84);
  const facePlaneW = 1.0 - smoothstep(0.68, 1.38, faceR);
  const nosePeakW = Math.exp(-0.5 * (Math.pow(lx / (cfg.face_rx * 0.42), 2) + Math.pow((ly - 0.004) / (cfg.face_ry * 0.36), 2)));
  // Keep 100% uniform across brows/eyes/nose/lips; taper gently ONLY below lower lip into chin tip!
  const chinAnchor = smoothstep(cfg.face_ry * 1.04, cfg.face_ry * 0.58, ly);
  const turnEnv = 1.0 - smoothstep(0.95, 1.45, faceR);

  let pLxOff = axS * (0.0048 * facePlaneW + 0.0013 * nosePeakW) * (0.38 + 0.62 * chinAnchor);
  let pLyOff = ayS * (0.0042 * facePlaneW) * (0.50 + 0.50 * chinAnchor);

  // Subtle restrained cylindrical depth scale (keeps both eye orbits symmetrical & natural)
  const farSide = Math.max(0, lx * axS) / (cfg.face_rx * 1.65);
  const nearSide = Math.max(0, -lx * axS) / (cfg.face_rx * 1.65);
  const depthScale = 1.0 - Math.min(0.024, farSide * 0.020) * turnEnv + Math.min(0.016, nearSide * 0.014) * turnEnv;
  pLxOff += lx * (depthScale - 1.0);

  if (Math.abs(pLxOff) > 1e-6 || Math.abs(pLyOff) > 1e-6) {
    x += pLxOff * cT - pLyOff * sT;
    y += pLxOff * sT + pLyOff * cT;
  }

  // 3. Length-Preserving Hair Arc-Pendulum + Independent Silver Tassel Earring Physics (head mesh only!)
  if (!isMouthPatch && !isEyePart) {
    if (outsideFace > 0.001) {
      const midFall = smoothstep(-0.020, 0.045, ly);
      const tipFall = smoothstep(0.015, 0.080, ly);
      if (midFall > 0.001) {
        const leftBand = smoothstep(-cfg.face_rx * 0.35, -cfg.face_rx * 1.02, lx) * outsideFace;
        const rightBand = smoothstep(cfg.face_rx * 0.35, cfg.face_rx * 1.02, lx) * outsideFace;

        if (leftBand > 0.001) {
          const theta = leftBand * (angMidL * midFall * 0.55 + angTipL * tipFall * 0.45);
          const cA = Math.cos(theta), sA = Math.sin(theta);
          const dxH = x - pLx, dyH = y - pLy;
          x = pLx + dxH * cA + dyH * sA;
          y = pLy - dxH * sA + dyH * cA;
          y += hy * 0.0032 * leftBand * tipFall;
        }
        if (rightBand > 0.001) {
          const theta = rightBand * (angMidR * midFall * 0.55 + angTipR * tipFall * 0.45);
          const cA = Math.cos(theta), sA = Math.sin(theta);
          const dxH = x - pRx, dyH = y - pRy;
          x = pRx + dxH * cA + dyH * sA;
          y = pRy - dxH * sA + dyH * cA;
          y += hy * 0.0032 * rightBand * tipFall;
        }
      }

      // Independent low-damping silver tassel earring swing pivoted right at earlobes!
      if (Math.abs(earringX) > 0.001) {
        const earrings = [
          [eStudLx, eStudLy, 1.0],
          [eStudRx, eStudRy, 0.92]
        ];
        for (let ei = 0; ei < 2; ei++) {
          const sx = earrings[ei][0], sy = earrings[ei][1], amp = earrings[ei][2];
          const ex = x - sx, ey = y - sy;
          // Local coordinates along hanging tassel (vertical gravity axis)
          const horizW = Math.exp(-0.5 * Math.pow(ex / 0.016, 2));
          const dropW = smoothstep(0.002, 0.018, ey) * smoothstep(0.072, 0.048, ey);
          const ew = horizW * dropW * outsideFace;
          if (ew > 0.01) {
            const eth = Math.max(-0.18, Math.min(0.18, earringX * 0.145 * amp)) * ew;
            const cE = Math.cos(eth), sE = Math.sin(eth);
            x = sx + ex * cE + ey * sE;
            y = sy - ex * sE + ey * cE;
          }
        }
      }
    }
  }

  // 4. 100% Rigid-body whole-head rotation around neck pivot + 1:1 Neck FK sync (ZERO chin slip!)
  const dxR = x - pxN, dyR = y - pyN;
  x = pxN + dxR * cr - dyR * sr;
  y = pyN + dxR * sr + dyR * cr;

  x += neckFK.x + explodeX;
  y += neckFK.y + explodeY;
  return [x, y];
}

function updatePurpleHeadMesh(mesh, cfg, opts, explodeX = 0, explodeY = 0) {
  const ctx = preparePurpleHeadContext(cfg, opts, explodeX, explodeY);
  const uv = mesh.baseUV;
  const pos = mesh.posArr;
  for (let i = 0; i < mesh.numVerts; i++) {
    const [x, y] = computePurpleHeadVertex(uv[i * 2], uv[i * 2 + 1], ctx);
    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

// Tilted-coordinate sub-mesh updater for Purple Poses Head v2 Stencil Eyes & Blink!
function updatePurpleSubHeadMesh(mesh, cfg, baseOpts, sub = {}) {
  const opts = {
    ...baseOpts,
    isEyePart: true,
    skipEyeExpr: !!sub.skipEyeExpr
  };
  const ctx = preparePurpleHeadContext(cfg, opts, (sub.explodeX || 0), (sub.explodeY || 0));
  const aspect = cfg.aspect;
  const tilt = cfg.head_tilt_rad || 0.0;
  const cT = Math.cos(tilt), sT = Math.sin(tilt);
  const cx = sub.centerU || cfg.face_uv[0];
  const cy = sub.centerV || cfg.face_uv[1];
  const scale = sub.scale || 1.0;
  const shiftLocalX = sub.shiftLocalX || 0;
  const shiftLocalY = sub.shiftLocalY || 0;
  const blinkClose = sub.blinkClose || 0;
  const apH = sub.apH || 0.010;
  const closeLocalY = apH * 0.24;

  const uv = mesh.baseUV;
  const pos = mesh.posArr;
  for (let i = 0; i < mesh.numVerts; i++) {
    let u = uv[i * 2];
    let v = uv[i * 2 + 1];

    // Work cleanly in aspect-corrected tilted eye-local coordinates (elx along slit, ely across lid)
    let dx = (u - cx) * aspect;
    let dy = v - cy;
    let elx = dx * cT + dy * sT;
    let ely = -dx * sT + dy * cT;

    if (scale !== 1.0) {
      elx *= scale;
      ely *= scale;
    }
    elx += shiftLocalX;
    ely += shiftLocalY;

    if (blinkClose > 0.001) {
      if (sub.isLash) {
        // Upper lash sweeps down cleanly keeping full stroke thickness (smooth wide transition prevents edge kink)
        const upperLashMask = smoothstep(closeLocalY + apH * 0.14, closeLocalY - apH * 0.22, ely);
        ely += (closeLocalY - (-apH * 0.30)) * blinkClose * 0.80 * upperLashMask;
      } else {
        // Sclera narrows cleanly from top toward lower lid -> Stencil smoothly clips iris & gloss!
        const upperWeight = smoothstep(closeLocalY + apH * 0.14, closeLocalY - apH * 0.65, ely);
        ely = ely + (closeLocalY - ely) * blinkClose * (0.20 + 0.80 * upperWeight);
      }
    }

    // Rotate back to UV space
    u = cx + (elx * cT - ely * sT) / aspect;
    v = cy + (elx * sT + ely * cT);

    const [x, y] = computePurpleHeadVertex(u, v, ctx);
    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

// Shared WebGL2 Hardware Stencil 4-Layer Eyes + Zero-Ghosting Blink Renderer for all 3 Purple Poses!
function drawPurpleEyesAndBlink(poseId, cfg, headOpts, w, h, offsetX, offsetY, baseScale, ex) {
  const em = purpleEyeMeshes[poseId];
  const eInfo = cfg.eyes_v2;
  if (!em || !eInfo) return;

  const openEyeOpacity = 1.0 - smoothstep(0.46, 0.72, state.blink);
  const eyelidClose = smoothstep(0.0, 0.68, state.blink);
  const eyeEx = ex * 0.24;

  if (openEyeOpacity > 0.01 || ex > 0.02) {
    const eyeAlpha = Math.max(openEyeOpacity, ex);
    const gX = state.gazeX;
    const gY = state.gazeY;
    const irisScale = 1.0 + state.pupilPulse;
    const jX = state.eyeJellyX * state.physicsScale * 0.0018;
    const jY = state.eyeJellyY * state.physicsScale * 0.0008;

    const sides = [
      {
        ref: 1, key: "L", info: eInfo.L,
        scleraMesh: em.eyeLSclera, scleraTex: textures[`${poseId}_eye_L_sclera`],
        irisMesh: em.eyeLIris, irisTex: textures[`${poseId}_eye_L_iris`],
        glossMesh: em.eyeLGloss, glossTex: textures[`${poseId}_eye_L_gloss`],
        lashMesh: em.eyeLLash, lashTex: textures[`${poseId}_eye_L_lash`]
      },
      {
        ref: 2, key: "R", info: eInfo.R,
        scleraMesh: em.eyeRSclera, scleraTex: textures[`${poseId}_eye_R_sclera`],
        irisMesh: em.eyeRIris, irisTex: textures[`${poseId}_eye_R_iris`],
        glossMesh: em.eyeRGloss, glossTex: textures[`${poseId}_eye_R_gloss`],
        lashMesh: em.eyeRLash, lashTex: textures[`${poseId}_eye_R_lash`]
      }
    ];

    for (const ec of sides) {
      const apW = ec.info.aperture_uv[0] * cfg.aspect;
      const apH = ec.info.aperture_uv[1];
      // Restrained poised binocular gaze with asymmetric vertical clamp (tight upward limit prevents eye-roll!)
      const gazeLocalX = gX * apW * 0.24;
      const gazeLocalY = gY < 0 ? (gY * apH * 0.12) : (gY * apH * 0.24);

      // 1) Sclera writes hardware Stencil mask matching exact tilted almond aperture
      updatePurpleSubHeadMesh(ec.scleraMesh, cfg, headOpts, {
        explodeX: eyeEx, centerU: ec.info.center_uv[0], centerV: ec.info.center_uv[1],
        blinkClose: eyelidClose, apH
      });
      gl.enable(gl.STENCIL_TEST);
      gl.stencilMask(0xff);
      gl.stencilFunc(gl.ALWAYS, ec.ref, 0xff);
      gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
      drawTexturedMesh(ec.scleraMesh, ec.scleraTex, eyeAlpha, w, h, offsetX, offsetY, baseScale, 0, 0, 0.14, 0);

      // 2) Iris + Eye Jelly Gloss strictly clipped inside Sclera Stencil!
      gl.stencilMask(0x00);
      gl.stencilFunc(gl.EQUAL, ec.ref, 0xff);
      gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);

      updatePurpleSubHeadMesh(ec.irisMesh, cfg, headOpts, {
        explodeX: eyeEx, skipEyeExpr: true,
        centerU: ec.info.center_uv[0], centerV: ec.info.center_uv[1],
        shiftLocalX: gazeLocalX, shiftLocalY: gazeLocalY, scale: irisScale, apH
      });
      drawTexturedMesh(ec.irisMesh, ec.irisTex, eyeAlpha, w, h, offsetX, offsetY, baseScale);

      updatePurpleSubHeadMesh(ec.glossMesh, cfg, headOpts, {
        explodeX: eyeEx, skipEyeExpr: true,
        centerU: ec.info.center_uv[0], centerV: ec.info.center_uv[1],
        shiftLocalX: gazeLocalX + jX, shiftLocalY: gazeLocalY + jY, scale: irisScale, apH
      });
      drawTexturedMesh(ec.glossMesh, ec.glossTex, eyeAlpha, w, h, offsetX, offsetY, baseScale);

      gl.disable(gl.STENCIL_TEST);
      gl.stencilMask(0xff);

      // 3) Crisp Upper/Lower Lashes & Crease ON TOP
      updatePurpleSubHeadMesh(ec.lashMesh, cfg, headOpts, {
        explodeX: eyeEx, isLash: true,
        centerU: ec.info.center_uv[0], centerV: ec.info.center_uv[1],
        blinkClose: eyelidClose, apH
      });
      drawTexturedMesh(ec.lashMesh, ec.lashTex, eyeAlpha, w, h, offsetX, offsetY, baseScale);
    }
  }

  // 4) Zero-ghosting tight closed-eye blink patch (crossfades cleanly right after upper lid sweeps down!)
  const closedOpacity = smoothstep(0.48, 0.76, state.blink);
  if (closedOpacity > 0.01 || ex > 0.02) {
    updatePurpleSubHeadMesh(em.blink, cfg, headOpts, { explodeX: ex * 0.30, skipEyeExpr: false });
    drawTexturedMesh(em.blink, textures[`${poseId}_blink`], Math.max(closedOpacity, ex), w, h, offsetX, offsetY, baseScale);
  }
}

function evalPurpleHeadOpts(brExtra = 0, extra = {}) {
  const ph = state.hairBreezePhase || 0;
  const breezeAmp = state.autoIdle ? state.physicsScale : 0;
  return {
    ax: state.angleX, ay: state.angleY, az: state.angleZ,
    br: state.breath + brExtra,
    hx: state.hairX * state.physicsScale,
    hTipX: state.hairTipX * state.physicsScale,
    hy: state.hairY * state.physicsScale,
    earringX: state.earringX * state.physicsScale,
    breezeL: (Math.sin(ph * 1.15) * 0.65 + Math.sin(ph * 2.1 + 0.7) * 0.35) * breezeAmp,
    breezeR: (Math.sin(ph * 1.15 + 1.15) * 0.65 + Math.sin(ph * 2.1 + 1.9) * 0.35) * breezeAmp,
    blink: state.blink, mouth: state.mouth, mouthForm: state.mouthForm,
    gazeX: state.gazeX, gazeY: state.gazeY,
    scoldSquint: state.scoldSquint,
    surpriseWide: state.surpriseWide,
    smirkBrow: state.smirkBrow,
    coolGlance: state.coolGlance,
    poutAnnoy: state.poutAnnoy,
    idleBrowLift: state.idleBrowLift,
    ...extra
  };
}

// Pose 3 (#08 Purple Gown · Reclining Sofa Knee-Hug, 3:4, Barefoot Black Stockings!)
function updatePurpleSofaMeshes(explodeX = 0) {
  const cfg = PURPLE_POSES.purple_sofa;
  const asp = cfg.aspect;
  const br = state.breath;
  const bY = state.bustY * state.physicsScale;
  const bX = state.bustX * state.physicsScale;
  const hipP = state.hipRecoil * state.physicsScale;
  const calfP = state.calfSway * state.physicsScale;
  const headOpts = evalPurpleHeadOpts(0, { maxRightHairOut: 0.110, rollZDeg: 7.4, rollXDeg: 1.4 });
  const neckFK = evalPurpleNeckDelta(headOpts.ax, headOpts.ay, headOpts.az, headOpts.br);

  // Layer 1: Headless Body + Extended Neck (1:1 Neck FK lean from collarbone -> ZERO chin slip!) + Locked Cream Sofa + Thighs
  const uv = purpleSofaBodyMesh.baseUV;
  const pos = purpleSofaBodyMesh.posArr;
  for (let i = 0; i < purpleSofaBodyMesh.numVerts; i++) {
    const u = uv[i * 2], v = uv[i * 2 + 1];
    let x = (u - 0.5) * asp;
    let y = v - 0.5;

    // 0. Subtle anatomical neck column FK bend (0% at collarbone -> 100% at head pivot)
    const neckCol = Math.exp(-0.5 * Math.pow((u - cfg.neck_uv[0]) / 0.052, 2));
    const neckGrad = neckCol * smoothstep(cfg.neck_bot_v + 0.006, cfg.neck_uv[1] - 0.012, v);
    x += neckFK.x * neckGrad;
    y += neckFK.y * neckGrad;

    // Lush bust breathing & soft click Q-bounce (strictly below neck so neck stays 100% solid!)
    const bustW = gaussian(u - cfg.bust_uv[0], v - cfg.bust_uv[1], 0.095, 0.064) * smoothstep(0.340, 0.375, v);
    y -= br * 0.0062 * bustW;
    x += (u - cfg.bust_uv[0]) * asp * br * 0.028 * bustW;
    x += bX * 0.015 * bustW + (u - cfg.bust_uv[0]) * asp * (-bY * 0.16) * bustW;
    y += bY * 0.022 * bustW;

    // Bent knees & plush thighs gentle breath + click recoil (fades smoothly to 0 before sofa edges)
    const thighW = gaussian(u - cfg.hip_uv[0], v - cfg.hip_uv[1], 0.115, 0.090) * smoothstep(0.68, 0.56, u);
    x += hipP * 0.008 * thighW;
    y -= (br * 0.0024 + Math.abs(hipP) * 0.004) * thighW;

    // Subtle knee hug ripple on calfSway
    const kneeW = gaussian(u - 0.585, v - 0.435, 0.085, 0.065);
    y -= calfP * 0.005 * kneeW;

    pos[i * 2] = x - explodeX * 0.28;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, purpleSofaBodyMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);

  // Layer 2: Foreground Barefoot Black-Stockinged Calves & Feet (ZERO sofa warp!)
  const act = state.footTap;
  const idleSway = state.autoIdle ? Math.sin(state.danglePhase * 1.15) * 0.18 * state.physicsScale : 0;
  const fCurl = act + idleSway + calfP * 0.45;
  const bCurl = act * 0.82 + (state.autoIdle ? Math.sin(state.danglePhase * 1.15 - 0.55) * 0.16 * state.physicsScale : 0) + calfP * 0.30;

  const fuv = purpleSofaFeetMesh.baseUV;
  const fpos = purpleSofaFeetMesh.posArr;
  for (let i = 0; i < purpleSofaFeetMesh.numVerts; i++) {
    const u = fuv[i * 2], v = fuv[i * 2 + 1];
    let x = (u - 0.5) * asp;
    let y = v - 0.5;

    const cutV = 0.590 - 0.58 * (u - 0.690);
    const seamW = smoothstep(0.015, 0.085, v - cutV);

    if (seamW > 0.001) {
      const isBack = smoothstep(0.835, 0.875, u) * smoothstep(0.715, 0.655, v);
      const isFront = 1.0 - isBack;

      if (isFront > 0.01) {
        const ax = (cfg.ankle_F_uv[0] - 0.5) * asp;
        const ay = cfg.ankle_F_uv[1] - 0.5;
        const ang = -fCurl * 0.085 * seamW * isFront;
        const c = Math.cos(ang), s = Math.sin(ang);
        const dx = x - ax, dy = y - ay;
        x = ax + dx * c - dy * s;
        y = ay + dx * s + dy * c;
        const toeW = gaussian(u - cfg.toe_F_uv[0], v - cfg.toe_F_uv[1], 0.045, 0.030) * seamW * isFront;
        y -= fCurl * 0.0085 * toeW;
        x -= fCurl * 0.0040 * toeW;
      }

      if (isBack > 0.01) {
        const ax = (cfg.ankle_B_uv[0] - 0.5) * asp;
        const ay = cfg.ankle_B_uv[1] - 0.5;
        const ang = -bCurl * 0.075 * seamW * isBack;
        const c = Math.cos(ang), s = Math.sin(ang);
        const dx = x - ax, dy = y - ay;
        x = ax + dx * c - dy * s;
        y = ay + dx * s + dy * c;
        const toeW = gaussian(u - cfg.toe_B_uv[0], v - cfg.toe_B_uv[1], 0.045, 0.030) * seamW * isBack;
        y -= bCurl * 0.0075 * toeW;
        x -= bCurl * 0.0035 * toeW;
      }
    }

    fpos[i * 2] = x + explodeX * 0.22;
    fpos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, purpleSofaFeetMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, fpos);

  // Layer 3: Independent Eyeless Head + Purple Hair + Silver Earrings + Dedicated Speaking Mouth Patch!
  updatePurpleHeadMesh(purpleSofaHeadMesh, cfg, headOpts, explodeX * 0.14, 0);
  if (explodeX > 0.02 || state.mouth > 0.03) {
    updatePurpleHeadMesh(purpleSofaMouthMesh, cfg, { ...headOpts, isMouthPatch: true }, explodeX * 0.36, explodeX * 0.05);
  }
  return headOpts;
}

// Pose 4 (#08 Purple Gown · Kneeling Exaggerated S-Curve, 9:16, Barefoot!)
function updatePurpleKneelMesh(explodeX = 0) {
  const cfg = PURPLE_POSES.purple_kneel;
  const asp = cfg.aspect;
  const br = state.breath;
  const act = state.footTap; // Action = deep arch chest-lift + raised-arm hair caress + tucked barefoot toe-flex!
  const bY = state.bustY * state.physicsScale;
  const bX = state.bustX * state.physicsScale;
  const hipP = state.hipRecoil * state.physicsScale;
  const calfP = state.calfSway * state.physicsScale;
  const pitS = state.armpitShrug * state.physicsScale;
  const idleArch = state.autoIdle ? Math.sin(state.danglePhase * 0.95) * 0.14 * state.physicsScale : 0;
  const headOpts = evalPurpleHeadOpts(act * 0.55, { maxRightHairOut: 0.085, maxRightHairIn: 0.036, rollZDeg: 5.6, rollXDeg: 1.2 });
  const neckFK = evalPurpleNeckDelta(headOpts.ax, headOpts.ay, headOpts.az, headOpts.br);

  // Layer 1: Headless Body + Extended Neck (1:1 Neck FK) + Raised Left Arm (behind head!) + Collarbone Hand
  const uv = purpleKneelMesh.baseUV;
  const pos = purpleKneelMesh.posArr;
  for (let i = 0; i < purpleKneelMesh.numVerts; i++) {
    const u = uv[i * 2], v = uv[i * 2 + 1];
    let x = (u - 0.5) * asp;
    let y = v - 0.5;

    // 0. Subtle anatomical neck column FK bend (0% at collarbone -> 100% at head pivot)
    const neckCol = Math.exp(-0.5 * Math.pow((u - cfg.neck_uv[0]) / 0.062, 2));
    const neckGrad = neckCol * smoothstep(cfg.neck_bot_v + 0.006, cfg.neck_uv[1] - 0.014, v);
    x += neckFK.x * neckGrad;
    y += neckFK.y * neckGrad;

    const kneeAnchor = 1.0 - smoothstep(0.83, 0.90, v) * smoothstep(0.75, 0.64, u);

    // 1. Explosive Bust Deep-Arch Breath + Action Swell + Click Q-Bounce (strictly below neck!)
    const bustW = gaussian(u - cfg.bust_uv[0], v - cfg.bust_uv[1], 0.165, 0.084) * smoothstep(0.288, 0.325, v);
    const swell = br + act * 0.95 + idleArch * 0.35;
    y -= swell * 0.0085 * bustW;
    x -= swell * 0.0055 * bustW;
    x += (u - cfg.bust_uv[0]) * asp * swell * 0.032 * bustW;
    x += bX * 0.016 * bustW + (u - cfg.bust_uv[0]) * asp * (-bY * 0.18) * bustW;
    y += bY * 0.024 * bustW;

    // 2. Snatched Waist + Lush Rounded Hips S-Curve accent + Navel ticklish tuck!
    const hipW = gaussian(u - cfg.hip_uv[0], v - cfg.hip_uv[1], 0.155, 0.115) * kneeAnchor;
    x += (swell * 0.0045 + hipP * 0.010) * hipW;
    y -= Math.abs(hipP) * 0.0045 * hipW;
    const navT = state.navelTuck * state.physicsScale;
    if (Math.abs(navT) > 0.001) {
      const navW = gaussian(u - 0.415, v - 0.562, 0.090, 0.055);
      x += (u - 0.415) * asp * (-navT * 0.068) * navW;
      y -= navT * 0.0068 * navW;
    }

    // 3. Raised Left Arm (behind hair) graceful hair-caress sway on action & breath + ticklish armpit shrug flinch!
    const armUpW = gaussian(u - cfg.arm_up_uv[0], v - cfg.arm_up_uv[1], 0.120, 0.110) * smoothstep(0.615, 0.680, u);
    if (armUpW > 0.001) {
      const aLift = (act * 0.011 + br * 0.004 + idleArch * 0.003);
      y -= aLift * armUpW;
      x += aLift * 0.55 * armUpW;
    }
    if (Math.abs(pitS) > 0.001) {
      const pitW = gaussian(u - 0.635, v - 0.345, 0.085, 0.068) * smoothstep(0.555, 0.605, u);
      const armFlinchW = gaussian(u - 0.76, v - 0.24, 0.135, 0.115) * smoothstep(0.60, 0.67, u);
      x -= pitS * (0.0085 * pitW + 0.011 * armFlinchW);
      y += pitS * (-0.0065 * pitW + 0.010 * armFlinchW);
    }

    // 4. Collarbone Right Hand gentle caress glide (strictly below neck!)
    const armColW = gaussian(u - cfg.arm_collar_uv[0], v - cfg.arm_collar_uv[1], 0.090, 0.070) * smoothstep(0.285, 0.308, v);
    y -= (act * 0.006 + br * 0.0035) * armColW;
    x += act * 0.004 * armColW;

    // 5. Tucked Barefoot Black-Stockinged Foot subtle toe-curl & arch flex (NO heel-tap!)
    const footW = gaussian(u - cfg.foot_uv[0], v - cfg.foot_uv[1], 0.095, 0.048) * smoothstep(0.71, 0.78, u);
    if (footW > 0.001) {
      const fPulse = act * 0.75 + calfP * 0.45 + idleArch * 0.25;
      y -= fPulse * 0.008 * footW;
      x -= fPulse * 0.004 * footW;
    }

    pos[i * 2] = x - explodeX * 0.24;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, purpleKneelMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);

  // Layer 2: Independent Eyeless Head + Purple Hair + Silver Earrings + Dedicated Speaking Mouth Patch!
  updatePurpleHeadMesh(purpleKneelHeadMesh, cfg, headOpts, explodeX * 0.16, 0);
  if (explodeX > 0.02 || state.mouth > 0.03) {
    updatePurpleHeadMesh(purpleKneelMouthMesh, cfg, { ...headOpts, isMouthPatch: true }, explodeX * 0.38, explodeX * 0.05);
  }
  return headOpts;
}

// Pose 5 (#08 Purple Gown · Seated on Floor Leaning Back Diagonal, 9:16, Silver-Black Stilettos!)
function updatePurpleFloorMesh(explodeX = 0) {
  const cfg = PURPLE_POSES.purple_floor;
  const asp = cfg.aspect;
  const br = state.breath;
  const act = state.footTap; // Action = elevated crossed-leg silver-black stiletto sway + collarbone glide!
  const bY = state.bustY * state.physicsScale;
  const bX = state.bustX * state.physicsScale;
  const hipP = state.hipRecoil * state.physicsScale;
  const calfP = state.calfSway * state.physicsScale;
  const idleSway = state.autoIdle ? Math.sin(state.danglePhase * 1.25) * 0.032 * state.physicsScale : 0;
  // Slightly gentler right-hair outward sway so right hair passes smoothly behind resting left fingertips!
  const headOpts = evalPurpleHeadOpts(0, { maxRightHairOut: 0.055, maxRightHairIn: 0.032, rollZDeg: 5.6, rollXDeg: 1.2 });
  const neckFK = evalPurpleNeckDelta(headOpts.ax, headOpts.ay, headOpts.az, headOpts.br);

  // Real anatomical foreground knee joint & ankle pivots (TRUE rigid knee-down swing like executive sitting!)
  const kneeX = (cfg.knee_fg_uv[0] - 0.5) * asp;
  const kneeY = cfg.knee_fg_uv[1] - 0.5;
  const ankX = (cfg.ankle_fg_uv[0] - 0.5) * asp;
  const ankY = cfg.ankle_fg_uv[1] - 0.5;
  // Negative angle (in Y-down space) rotates the right-pointing lower leg & stiletto UPWARD gracefully around real knee!
  const heelAngle = -(idleSway + act * 0.115 + calfP * 0.062);
  const ankleFlick = -(act * 0.032 + calfP * 0.018);

  // Helper so left hand moves identically on both body & foreground fingertips overlay!
  const evalCollarArmDelta = (u, v) => {
    const w = gaussian(u - cfg.arm_collar_uv[0], v - cfg.arm_collar_uv[1], 0.100, 0.085) * smoothstep(0.415, 0.455, u);
    return [-act * 0.0032 * w, -(act * 0.0058 + br * 0.0028) * w];
  };

  // Layer 1: Headless Body + Extended Neck (1:1 Neck FK) + Supporting Arm + Reconstructed Back Leg (ZERO leg distortion!)
  const uv = purpleFloorMesh.baseUV;
  const pos = purpleFloorMesh.posArr;
  for (let i = 0; i < purpleFloorMesh.numVerts; i++) {
    const u = uv[i * 2], v = uv[i * 2 + 1];
    let x = (u - 0.5) * asp;
    let y = v - 0.5;

    const palmPin = 1.0 - smoothstep(0.18, 0.06, Math.hypot(u - cfg.support_hand_uv[0], v - cfg.support_hand_uv[1]));

    // 0. Subtle anatomical neck column FK bend (0% at collarbone -> 100% at head pivot)
    const neckCol = Math.exp(-0.5 * Math.pow((u - cfg.neck_uv[0]) / 0.056, 2));
    const neckGrad = neckCol * smoothstep(cfg.neck_bot_v + 0.006, cfg.neck_uv[1] - 0.012, v);
    x += neckFK.x * neckGrad;
    y += neckFK.y * neckGrad;

    // 1. Explosive Bust Breathing + Click Q-Bounce (strictly below neck!)
    const bustW = gaussian(u - cfg.bust_uv[0], v - cfg.bust_uv[1], 0.145, 0.080) * palmPin * smoothstep(0.282, 0.318, v);
    y -= br * 0.0072 * bustW;
    x += (u - cfg.bust_uv[0]) * asp * br * 0.028 * bustW;
    x += bX * 0.015 * bustW + (u - cfg.bust_uv[0]) * asp * (-bY * 0.17) * bustW;
    y += bY * 0.023 * bustW;

    // 2. Left Collarbone Hand graceful glide on action & breath
    const [adx, ady] = evalCollarArmDelta(u, v);
    x += adx; y += ady;

    // 3. Lush Crossed Thighs & Hips recoil + Navel tuck + Support-hand slight dip flinch!
    const hipW = gaussian(u - cfg.hip_uv[0], v - cfg.hip_uv[1], 0.155, 0.105) * palmPin;
    x += hipP * 0.0085 * hipW;
    y -= Math.abs(hipP) * 0.0045 * hipW;
    const navT = state.navelTuck * state.physicsScale;
    if (Math.abs(navT) > 0.001) {
      const navW = gaussian(u - 0.39, v - 0.49, 0.085, 0.052) * palmPin;
      x += (u - 0.39) * asp * (-navT * 0.060) * navW;
      y -= navT * 0.0060 * navW;
    }
    const hFl = state.handFlinch * state.physicsScale;
    if (Math.abs(hFl) > 0.001) {
      // Gentle playful off-balance dip when her floor-supporting wrist/arm is poked!
      const supW = gaussian(u - 0.18, v - 0.48, 0.12, 0.14) * smoothstep(0.26, 0.14, u);
      const bodyDip = smoothstep(0.68, 0.34, v) * palmPin;
      y += hFl * (0.0095 * supW + 0.0055 * bodyDip);
      x -= hFl * 0.0050 * bodyDip;
    }

    pos[i * 2] = x - explodeX * 0.24;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, purpleFloorMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);

  // Layer 1B: Dedicated Foreground Knee-Down Lower Leg + Silver-Black Stiletto
  // (TRUE RIGID WHOLE-SHIN KNEE ROTATION around real knee joint -> ZERO mid-shin bend, ZERO back-leg drag!)
  const kneePalmPin = 1.0 - smoothstep(0.18, 0.06, Math.hypot(cfg.knee_fg_uv[0] - cfg.support_hand_uv[0], cfg.knee_fg_uv[1] - cfg.support_hand_uv[1]));
  const kneeHipW = gaussian(cfg.knee_fg_uv[0] - cfg.hip_uv[0], cfg.knee_fg_uv[1] - cfg.hip_uv[1], 0.155, 0.105) * kneePalmPin;
  const kneeShiftX = hipP * 0.0085 * kneeHipW;
  const kneeShiftY = -Math.abs(hipP) * 0.0045 * kneeHipW;

  const luv = purpleFloorLegMesh.baseUV;
  const lpos = purpleFloorLegMesh.posArr;
  for (let i = 0; i < purpleFloorLegMesh.numVerts; i++) {
    const u = luv[i * 2], v = luv[i * 2 + 1];
    let x = (u - 0.5) * asp;
    let y = v - 0.5;

    // Distance along shin axis from real knee joint (normalized aspect-corrected coords)
    const sShin = (x - kneeX) * 0.768 + (y - kneeY) * 0.640;
    // 100% uniform (1.0) right past kneecap all the way to stiletto tip -> ZERO rubber shin bend!
    const kneeW = smoothstep(-0.010, 0.020, sShin);

    if (kneeW > 0.001) {
      // 1) Subtle secondary ankle/stiletto flick before whole-shin rotation
      const shoeW = smoothstep(0.79, 0.84, v) * kneeW;
      if (shoeW > 0.001) {
        const aT = ankleFlick * shoeW;
        const cA = Math.cos(aT), sA = Math.sin(aT);
        const dxA = x - ankX, dyA = y - ankY;
        x = ankX + dxA * cA - dyA * sA;
        y = ankY + dxA * sA + dyA * cA;
      }
      // 2) TRUE RIGID WHOLE-SHIN ROTATION directly around real knee joint!
      const theta = heelAngle * kneeW;
      const cK = Math.cos(theta), sK = Math.sin(theta);
      const dxK = x - kneeX, dyK = y - kneeY;
      x = kneeX + dxK * cK - dyK * sK;
      y = kneeY + dxK * sK + dyK * cK;
    }

    lpos[i * 2] = x + kneeShiftX - explodeX * 0.08;
    lpos[i * 2 + 1] = y + kneeShiftY;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, purpleFloorLegMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, lpos);

  // Layer 2: Independent Head + Purple Hair + Silver Earrings + Dedicated Speaking Mouth Patch!
  updatePurpleHeadMesh(purpleFloorHeadMesh, cfg, headOpts, explodeX * 0.12, 0);
  if (explodeX > 0.02 || state.mouth > 0.03) {
    updatePurpleHeadMesh(purpleFloorMouthMesh, cfg, { ...headOpts, isMouthPatch: true }, explodeX * 0.36, explodeX * 0.05);
  }

  // Layer 3: Foreground Resting Left Fingertips (cleanly IN FRONT of right hair tips!)
  const huv = purpleFloorHandMesh.baseUV;
  const hpos = purpleFloorHandMesh.posArr;
  for (let i = 0; i < purpleFloorHandMesh.numVerts; i++) {
    const u = huv[i * 2], v = huv[i * 2 + 1];
    const [adx, ady] = evalCollarArmDelta(u, v);
    hpos[i * 2] = (u - 0.5) * asp + adx + explodeX * 0.28;
    hpos[i * 2 + 1] = (v - 0.5) + ady;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, purpleFloorHandMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, hpos);
  return headOpts;
}

// Shared head vertex transform with REAL anatomical jaw + cheek + lip + 5 distinct mesh expressions!
function computeHeadVertex(u, v, opts) {
  const {
    ax, ay, az, br, hx, hTipX, hy, breezeL, breezeR,
    bodySwayX, bodyBreathY, rot, cr, sr, explodeX, explodeY,
    isMouthPatch, mouth, mouthForm,
    scoldSquint, surpriseWide, smirkBrow, coolGlance, poutAnnoy
  } = opts;
  const pivotX = 0.0;
  const pivotY = 0.202 - 0.5;
  const faceU = 0.50;
  const faceV = 0.150;

  // Measured exact anatomical mouth coordinates on 756x1344:
  // Upper lip top line: y=236 (v=0.1756), Lip split: y=239 (v=0.1778), Lower lip bottom: y=250 (v=0.1860), Chin tip: y=266 (v=0.1979)
  const mU = 0.500;
  const mLipTopV = 0.1756;
  const mSplitV = 0.1782;

  let uu = u;
  let vv = v;

  if (isMouthPatch) {
    // Spotless mouth_open_patch (strictly y=232..253, 13px above chin -> ZERO chin artifact!)
    // Anatomically unfolds downward from upper lip line, plus vowel width shaping (O/U narrow <-> A/E/I wide)
    const openScaleY = 0.52 + mouth * 0.72;
    const widthScaleX = 1.0 + mouthForm * 0.14 * Math.min(1.0, mouth * 1.3);
    uu = mU + (u - mU) * widthScaleX;
    if (v >= mLipTopV) {
      vv = mLipTopV + (v - mLipTopV) * openScaleY;
    } else {
      // Subtle upper-lip arch lift on open vowels
      vv = mLipTopV + (v - mLipTopV) * (0.96 + mouth * 0.06) - mouth * 0.0006;
    }
  } else if (!opts.isGlasses) {
    // 1) Whole lower jaw & chin hinge drop! (Real speech moves the chin & jawline, not just two lips!)
    // Covers lower lip, chin skin, and chin black outline (v=0.179..0.205, u=0.43..0.57) smoothly
    const jawHoriz = Math.exp(-0.5 * Math.pow((u - mU) / 0.058, 2));
    const jawVert = smoothstep(0.177, 0.185, v) * smoothstep(0.214, 0.199, v);
    const jawW = jawHoriz * jawVert;
    vv += mouth * 0.0042 * jawW; // ~5.6px real jaw drop at full open!

    // 2) Subtle closed-lip press when mouth is near 0 (gives crisp closed -> open contrast!)
    const closedAmt = 1.0 - smoothstep(0.0, 0.25, mouth);
    const upperPressW = gaussian(u - mU, v - 0.1765, 0.018, 0.0030);
    const lowerPressW = gaussian(u - mU, v - 0.1815, 0.018, 0.0035);
    vv += closedAmt * (0.0008 * upperPressW - 0.0010 * lowerPressW);

    // 3) Cheek / mouth-corner muscle response to vowel width (O/U pursing vs A/E/I widening)
    const cheekW = gaussian(u - mU, v - 0.181, 0.044, 0.016);
    uu = mU + (u - mU) * (1.0 + mouthForm * 0.075 * mouth * cheekW);
    // Slight narrowing of lower chin contour when jaw drops so face stays slender & natural
    uu = mU + (uu - mU) * (1.0 - mouth * 0.022 * jawW);

    // 4) Zero-ghosting pure-mesh facial expressions (skipped for rigid iris/gloss so pupils stay circular!)
    if (!opts.skipEyeExpr) {
      const idleBrow = opts.idleBrowLift || 0;
      if (Math.abs(idleBrow) > 0.001) {
        const lBrowI = gaussian(u - 0.456, v - 0.129, 0.025, 0.0055);
        const rBrowI = gaussian(u - 0.544, v - 0.129, 0.025, 0.0055);
        vv -= idleBrow * (0.0018 * lBrowI + 0.0009 * rBrowI);
      }
      if (scoldSquint > 0.001) {
        const lUpperLid = gaussian(u - 0.456, v - 0.1385, 0.024, 0.0055);
        const rUpperLid = gaussian(u - 0.544, v - 0.1385, 0.024, 0.0055);
        const lLowerLid = gaussian(u - 0.456, v - 0.1480, 0.022, 0.0045);
        const rLowerLid = gaussian(u - 0.544, v - 0.1480, 0.022, 0.0045);
        const lBrowIn = gaussian(u - 0.468, v - 0.129, 0.018, 0.005);
        const rBrowIn = gaussian(u - 0.532, v - 0.129, 0.018, 0.005);
        vv += scoldSquint * (0.0020 * (lUpperLid + rUpperLid) - 0.0010 * (lLowerLid + rLowerLid) + 0.0016 * (lBrowIn + rBrowIn));
      }

      if (surpriseWide > 0.001) {
        const lUpperLid = gaussian(u - 0.456, v - 0.1385, 0.023, 0.0048);
        const rUpperLid = gaussian(u - 0.544, v - 0.1385, 0.023, 0.0048);
        const lBrow = gaussian(u - 0.454, v - 0.128, 0.026, 0.0055);
        const rBrow = gaussian(u - 0.546, v - 0.128, 0.026, 0.0055);
        vv -= surpriseWide * (0.0015 * (lUpperLid + rUpperLid) + 0.0025 * (lBrow + rBrow));
      }

      if (smirkBrow > 0.001) {
        const lBrowOut = gaussian(u - 0.444, v - 0.127, 0.024, 0.0055);
        const rBrowIn = gaussian(u - 0.538, v - 0.129, 0.022, 0.0050);
        const lLower = gaussian(u - 0.454, v - 0.1480, 0.021, 0.0042);
        const rLower = gaussian(u - 0.546, v - 0.1480, 0.021, 0.0042);
        const lCorner = gaussian(u - 0.482, v - 0.1785, 0.013, 0.0045);
        const rCorner = gaussian(u - 0.518, v - 0.1785, 0.013, 0.0045);
        vv += smirkBrow * (-0.0026 * lBrowOut + 0.0012 * rBrowIn - 0.0009 * (lLower + rLower) - 0.0013 * (lCorner + rCorner * 0.65));
      }

      if (coolGlance > 0.001) {
        const lUpperLid = gaussian(u - 0.456, v - 0.1385, 0.024, 0.0052);
        const rUpperLid = gaussian(u - 0.544, v - 0.1385, 0.024, 0.0052);
        const lBrow = gaussian(u - 0.458, v - 0.129, 0.024, 0.0050);
        const rBrow = gaussian(u - 0.542, v - 0.129, 0.024, 0.0050);
        vv += coolGlance * (0.0018 * (lUpperLid + rUpperLid) + 0.0012 * (lBrow + rBrow));
      }

      if (poutAnnoy > 0.001) {
        const lBrowIn = gaussian(u - 0.468, v - 0.129, 0.017, 0.0050);
        const rBrowIn = gaussian(u - 0.532, v - 0.129, 0.017, 0.0050);
        const lBrowOut = gaussian(u - 0.436, v - 0.127, 0.018, 0.0050);
        const rBrowOut = gaussian(u - 0.564, v - 0.127, 0.018, 0.0050);
        const lLower = gaussian(u - 0.456, v - 0.1480, 0.020, 0.0042);
        const rLower = gaussian(u - 0.544, v - 0.1480, 0.020, 0.0042);
        vv += poutAnnoy * (0.0020 * (lBrowIn + rBrowIn) - 0.0012 * (lBrowOut + rBrowOut) - 0.0008 * (lLower + rLower));
      }
    }
  }

  let x = (uu - 0.5) * ASPECT;
  let y = vv - 0.5;

  // 1. Proportion-Preserving Flat-Top 3D Spherical Head Turn (locks brow-eye-nose-mouth spacing -> ZERO long-face / huge-forehead!)
  const axS = Math.tanh(ax * 0.90);
  const ayBase = ay < 0 ? (Math.tanh(ay * 0.85) * 0.78) : (Math.tanh(ay * 0.85) * 0.86);
  const ayHead = (opts.isSitting && ayBase < 0) ? ayBase * 0.78 : ayBase;
  const fDist = Math.hypot((u - faceU) / 0.072, (v - 0.156) / 0.048);
  // Flat 1.0 plateau across entire brow-eye-nose-lip triangle -> zero midface stretch or forehead bloat!
  const facePlaneW = 1.0 - smoothstep(0.62, 1.38, fDist);
  const nosePeakW = gaussian(u - faceU, v - 0.158, 0.028, 0.022);
  // Keep uniform down through lips (v=0.178), tapering gently ONLY into chin tip (v=0.198..0.208)!
  const chinAnchor = smoothstep(0.208, 0.184, v);
  const outerHairParallax = gaussian(u - faceU, v - 0.140, 0.145, 0.095) * smoothstep(0.215, 0.145, v);

  x += axS * (0.0052 * facePlaneW + 0.0014 * nosePeakW) * (0.35 + 0.65 * chinAnchor);
  const ayJawDamp = (opts.isSitting && ayHead < 0) ? (1.0 - smoothstep(0.182, 0.205, v) * 0.45) : 1.0;
  y += ayHead * (0.0046 * facePlaneW * ayJawDamp + 0.0014 * outerHairParallax * ayJawDamp);

  // Subtle restrained cylindrical foreshortening (no eye-orbit squash or diagonal shear!)
  const relU = u - faceU;
  const farSideFactor = Math.max(0, relU * axS) / 0.11;
  const nearSideFactor = Math.max(0, -relU * axS) / 0.11;
  const depthScaleX = 1.0 - Math.min(0.026, farSideFactor * 0.022) + Math.min(0.018, nearSideFactor * 0.015);
  x *= depthScaleX;

  // Subtle 3D forward depth parallax for independent silver half-rim glasses (floats cleanly ahead of cheeks & nose!)
  if (opts.isGlasses) {
    const bridgeW = gaussian(u - faceU, v - 0.148, 0.085, 0.032);
    x += axS * 0.0024 * (0.45 + 0.55 * bridgeW);
    y += ayHead * 0.0014 * (0.45 + 0.55 * bridgeW);
  }

  // 2. Bilateral length-preserving arc-pendulum hair physics (independent left/right curls + 2-stage S-wave!)
  if (!isMouthPatch && !opts.isGlasses && !opts.isEyePart) {
    const leftBand = smoothstep(0.478, 0.422, u);
    const rightBand = smoothstep(0.522, 0.578, u);
    // Ear-level downward progression: root stays anchored, mid-curl bends smoothly, tips flutter with delayed S-wave
    const midFall = smoothstep(0.112, 0.185, v);
    const tipFall = smoothstep(0.158, 0.222, v);

    // Non-linear soft clamp: hair floats freely outward, gently cushioned inward so it NEVER crushes into neck/jaw!
    const softClamp = (val, negLimit, posLimit) => {
      if (val >= 0) return posLimit * Math.tanh(val / Math.max(0.001, posLimit));
      return -negLimit * Math.tanh(-val / Math.max(0.001, negLimit));
    };

    if (leftBand > 0.001 && midFall > 0.001) {
      // Left curl pivot near left temple/ear root (u=0.425, v=0.118)
      const px = (0.425 - 0.5) * ASPECT;
      const py = 0.118 - 0.5;
      // Positive angle swings hair right (inward toward neck -> softly limited); negative swings left (outward -> airy!)
      const rawMid = (hx * 0.095 + breezeL * 0.018);
      const rawTip = (hTipX * 0.115 + breezeL * 0.024);
      const angMid = softClamp(rawMid, 0.145, 0.055);
      const angTip = softClamp(rawTip, 0.185, 0.068);
      const theta = leftBand * (angMid * midFall * 0.58 + angTip * tipFall * 0.42);
      const cT = Math.cos(theta);
      const sT = Math.sin(theta);
      const dxH = x - px;
      const dyH = y - py;
      // Positive theta swings hair tip RIGHT (+x) along length-preserving circular arc (dyH > 0)
      x = px + dxH * cT + dyH * sT;
      y = py - dxH * sT + dyH * cT;
      // Airy outward lift + subtle vertical inertia ONLY on tips (never vertically flattens crown/mid hair!)
      y += hy * 0.0042 * leftBand * tipFall;
    }

    if (rightBand > 0.001 && midFall > 0.001) {
      // Right curl pivot near right temple/ear root (u=0.575, v=0.118)
      const px = (0.575 - 0.5) * ASPECT;
      const py = 0.118 - 0.5;
      // Positive angle swings hair right (outward -> airy!); negative swings left (inward toward neck -> softly limited!)
      const rawMid = (hx * 0.095 + breezeR * 0.018);
      const rawTip = (hTipX * 0.115 + breezeR * 0.024);
      const angMid = softClamp(rawMid, 0.055, 0.145);
      const angTip = softClamp(rawTip, 0.068, 0.185);
      const theta = rightBand * (angMid * midFall * 0.58 + angTip * tipFall * 0.42);
      const cT = Math.cos(theta);
      const sT = Math.sin(theta);
      const dxH = x - px;
      const dyH = y - py;
      x = px + dxH * cT + dyH * sT;
      y = py - dxH * sT + dyH * cT;
      y += hy * 0.0042 * rightBand * tipFall;
    }

    // Subtle soft crown volume buoyancy (keeps top hair airy without squashing)
    const crownW = gaussian(u - 0.50, v - 0.088, 0.075, 0.024);
    y -= (br - 0.5) * 0.0014 * crownW;
  }

  // 3. Rotate head smoothly around neck pivot
  const dx = x - pivotX;
  const dy = y - pivotY;
  x = pivotX + dx * cr - dy * sr;
  y = pivotY + dx * sr + dy * cr;

  // 4. Glue onto swaying/breathing neck (with exact 0px scale & pivot remapping for sitting pose!)
  if (opts.isSitting) {
    const sitPivotX = (SITTING_PIVOT_U - 0.5) * ASPECT;
    const sitPivotY = SITTING_PIVOT_V - 0.5;
    x = sitPivotX + (x - pivotX) * SITTING_HEAD_SCALE;
    y = sitPivotY + (y - pivotY) * SITTING_HEAD_SCALE;
  }
  x += bodySwayX + explodeX;
  // On sitting pose, never lift entire head upward off neck when looking up (ay < 0); only allow gentle downward nod!
  const headPitchY = opts.isSitting ? Math.max(0, ay) * 0.0032 : ay * 0.005;
  y += bodyBreathY + headPitchY + explodeY;
  return [x, y];
}

function getHeadTransformOpts(explodeX = 0, explodeY = 0, isMouthPatch = false) {
  const isSitting = state.pose === "sitting";
  const ax = state.angleX / 30.0;
  const ay = state.angleY / 30.0;
  const az = state.angleZ * (Math.PI / 180.0);
  const br = state.breath;
  const ws = state.weightShift;
  // Unified Body -> Neck -> Head FK: head pivot lands 1:1 on the exact deformed neck top!
  const neckFK = isSitting
    ? evalSittingNeckDelta(ax, ay, az, br)
    : evalStandingNeckDelta(ax, ay, az, br, ws);
  const bodySwayX = neckFK.x;
  const bodyBreathY = neckFK.y;
  // True head rotation around neck pivot (no opposing +ax cancellation term -> clean expressive head tilt!)
  const rot = isSitting ? (az * 0.62) : (az * 0.72);
  const ph = state.hairBreezePhase;
  const breezeAmp = state.autoIdle ? state.physicsScale : 0;
  return {
    isSitting,
    ax, ay, az, br,
    hx: state.hairX * state.physicsScale,
    hTipX: state.hairTipX * state.physicsScale,
    hy: state.hairY * state.physicsScale,
    breezeL: Math.sin(ph * 1.15) * 0.65 * breezeAmp + Math.sin(ph * 2.1 + 0.7) * 0.35 * breezeAmp,
    breezeR: Math.sin(ph * 1.15 + 1.15) * 0.65 * breezeAmp + Math.sin(ph * 2.1 + 1.9) * 0.35 * breezeAmp,
    bodySwayX, bodyBreathY,
    rot, cr: Math.cos(rot), sr: Math.sin(rot),
    explodeX, explodeY,
    isMouthPatch,
    mouth: state.mouth,
    mouthForm: state.mouthForm,
    scoldSquint: state.scoldSquint,
    surpriseWide: state.surpriseWide,
    smirkBrow: state.smirkBrow,
    coolGlance: state.coolGlance,
    poutAnnoy: state.poutAnnoy,
    idleBrowLift: state.idleBrowLift,
    skipEyeExpr: false,
    isGlasses: false,
    isEyePart: false
  };
}

function updateSubHeadMesh(mesh, baseOpts, sub = {}) {
  const opts = {
    ...baseOpts,
    explodeX: (baseOpts.explodeX || 0) + (sub.extraExplodeX || 0),
    explodeY: (baseOpts.explodeY || 0) + (sub.extraExplodeY || 0),
    skipEyeExpr: !!sub.skipEyeExpr,
    isGlasses: !!sub.isGlasses,
    isEyePart: !!sub.isEyePart
  };
  const uv = mesh.baseUV;
  const pos = mesh.posArr;
  const shiftU = sub.shiftU || 0;
  const shiftV = sub.shiftV || 0;
  const scale = sub.scale || 1.0;
  const cx = sub.centerU || 0.5;
  const cy = sub.centerV || 0.144;
  const blinkClose = sub.blinkClose || 0;
  const closeV = sub.closeV || (cy + 0.0024);

  for (let i = 0; i < mesh.numVerts; i++) {
    let u = uv[i * 2];
    let v = uv[i * 2 + 1];
    if (scale !== 1.0) {
      u = cx + (u - cx) * scale;
      v = cy + (v - cy) * scale;
    }
    u += shiftU;
    v += shiftV;
    // Real anatomical eyelid closing:
    // - Sclera narrows cleanly from top toward lower lid (clips iris smoothly via Stencil!)
    // - Upper lash translates downward keeping its full dark stroke thickness (never squashes thin!)
    if (blinkClose > 0.001) {
      if (sub.isLash) {
        const upperLashMask = smoothstep(closeV + 0.0005, closeV - 0.0022, v);
        v += (closeV - (cy - 0.0018)) * blinkClose * 0.85 * upperLashMask;
      } else {
        const upperWeight = smoothstep(closeV + 0.0012, closeV - 0.0052, v);
        v = v + (closeV - v) * blinkClose * (0.20 + 0.80 * upperWeight);
      }
    }
    const [x, y] = computeHeadVertex(u, v, opts);
    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

function updateHeadMesh(explodeX = 0, explodeY = 0) {
  const opts = getHeadTransformOpts(explodeX, explodeY, false);
  const uv = headMesh.baseUV;
  const pos = headMesh.posArr;
  for (let i = 0; i < headMesh.numVerts; i++) {
    const [x, y] = computeHeadVertex(uv[i * 2], uv[i * 2 + 1], opts);
    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, headMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

function updateMouthMesh(explodeX = 0, explodeY = 0) {
  const opts = getHeadTransformOpts(explodeX, explodeY, true);
  const uv = mouthMesh.baseUV;
  const pos = mouthMesh.posArr;
  for (let i = 0; i < mouthMesh.numVerts; i++) {
    const [x, y] = computeHeadVertex(uv[i * 2], uv[i * 2 + 1], opts);
    pos[i * 2] = x;
    pos[i * 2 + 1] = y;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, mouthMesh.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
}

function drawTexturedMesh(
  mesh, texture, opacity, w, h, offsetX, offsetY, scale,
  blushAmt = 0, trimCollar = 0, alphaCutoff = 0, glassesGlint = 0,
  cheekL = [0.452, 0.165], cheekR = [0.548, 0.165], cheekRad = [0.026, 0.015]
) {
  if (!texture || opacity <= 0.001) return;
  gl.useProgram(texProg);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_resolution"), w, h);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_offset"), offsetX, offsetY);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_scale"), scale);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_opacity"), opacity);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_blush"), blushAmt);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_cheekL"), cheekL[0], cheekL[1]);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_cheekR"), cheekR[0], cheekR[1]);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_cheekRad"), cheekRad[0], cheekRad[1]);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_trimCollar"), trimCollar);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_alphaCutoff"), alphaCutoff);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_glassesGlint"), glassesGlint);

  const aPos = gl.getAttribLocation(texProg, "a_pos");
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.posBuf);
  gl.enableVertexAttribArray(aPos);
  gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

  const aUv = gl.getAttribLocation(texProg, "a_uv");
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.uvBuf);
  gl.enableVertexAttribArray(aUv);
  gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, 0, 0);

  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, texture);
  gl.uniform1i(gl.getUniformLocation(texProg, "u_tex"), 0);

  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.triBuf);
  gl.drawElements(gl.TRIANGLES, mesh.triCount, gl.UNSIGNED_SHORT, 0);
}

function drawFloorShadow(cx, cy, rx, ry, rgba, w, h, offsetX, offsetY, scale) {
  const pos = shadowQuad.posArr;
  pos[0] = cx - rx; pos[1] = cy - ry;
  pos[2] = cx + rx; pos[3] = cy - ry;
  pos[4] = cx - rx; pos[5] = cy + ry;
  pos[6] = cx + rx; pos[7] = cy + ry;
  gl.bindBuffer(gl.ARRAY_BUFFER, shadowQuad.posBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);

  gl.useProgram(shadowProg);
  gl.uniform2f(gl.getUniformLocation(shadowProg, "u_resolution"), w, h);
  gl.uniform2f(gl.getUniformLocation(shadowProg, "u_offset"), offsetX, offsetY);
  gl.uniform1f(gl.getUniformLocation(shadowProg, "u_scale"), scale);
  gl.uniform4f(gl.getUniformLocation(shadowProg, "u_color"), rgba[0], rgba[1], rgba[2], rgba[3]);

  const aPos = gl.getAttribLocation(shadowProg, "a_pos");
  gl.bindBuffer(gl.ARRAY_BUFFER, shadowQuad.posBuf);
  gl.enableVertexAttribArray(aPos);
  gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

  const aUv = gl.getAttribLocation(shadowProg, "a_uv");
  gl.bindBuffer(gl.ARRAY_BUFFER, shadowQuad.uvBuf);
  gl.enableVertexAttribArray(aUv);
  gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, 0, 0);

  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, shadowQuad.triBuf);
  gl.drawElements(gl.TRIANGLES, shadowQuad.triCount, gl.UNSIGNED_SHORT, 0);
}

function drawWireframe(mesh, rgba, w, h, offsetX, offsetY, scale) {
  gl.useProgram(lineProg);
  gl.uniform2f(gl.getUniformLocation(lineProg, "u_resolution"), w, h);
  gl.uniform2f(gl.getUniformLocation(lineProg, "u_offset"), offsetX, offsetY);
  gl.uniform1f(gl.getUniformLocation(lineProg, "u_scale"), scale);
  gl.uniform4f(gl.getUniformLocation(lineProg, "u_color"), rgba[0], rgba[1], rgba[2], rgba[3]);

  const aPos = gl.getAttribLocation(lineProg, "a_pos");
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.posBuf);
  gl.enableVertexAttribArray(aPos);
  gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.lineBuf);
  gl.drawElements(gl.LINES, mesh.lineCount, gl.UNSIGNED_SHORT, 0);
}

// UI references
const slAngleX = document.getElementById("slAngleX");
const slAngleY = document.getElementById("slAngleY");
const slAngleZ = document.getElementById("slAngleZ");
const slBlink = document.getElementById("slBlink");
const slMouth = document.getElementById("slMouth");
const slFoot = document.getElementById("slFoot");
const slPhysics = document.getElementById("slPhysics");

const valAngleX = document.getElementById("valAngleX");
const valAngleY = document.getElementById("valAngleY");
const valAngleZ = document.getElementById("valAngleZ");
const valBlink = document.getElementById("valBlink");
const valMouth = document.getElementById("valMouth");
const valFoot = document.getElementById("valFoot");
const valPhysics = document.getElementById("valPhysics");

const chkFollow = document.getElementById("chkFollow");
const chkAuto = document.getElementById("chkAuto");
const chkVoice = document.getElementById("chkVoice");
const chkShowZones = document.getElementById("chkShowZones");
const zoneCanvas = document.getElementById("zoneCanvas");
const zoneCtx = zoneCanvas.getContext("2d");
const subtitleBar = document.getElementById("subtitleBar");
const topBrandEl = document.querySelector(".top-bar .brand");
const topActionsEl = document.querySelector(".top-bar .top-actions");
const txtSay = document.getElementById("txtSay");
const explodeTags = document.getElementById("explodeTags");
let lastStageLayout = null;
let lastBubbleCache = { left: NaN, top: NaN, placement: "", tail: NaN };

// Measured crown-top & head bounding anchors in character space for every pose
function getPoseHeadBubbleAnchor(pose = state.pose) {
  if (pose === "sitting") {
    const pivotY = 0.202 - 0.5;
    const sitPivotX = (SITTING_PIVOT_U - 0.5) * ASPECT;
    const sitPivotY = SITTING_PIVOT_V - 0.5;
    const mapX = (u) => sitPivotX + ((u - 0.5) * ASPECT) * SITTING_HEAD_SCALE;
    const mapY = (v) => sitPivotY + ((v - 0.5) - pivotY) * SITTING_HEAD_SCALE;
    return {
      cx: mapX(0.499),
      cyTop: mapY(0.0662),
      cxLeft: mapX(0.365),
      cxRight: mapX(0.614),
      cyFace: mapY(0.160)
    };
  }
  if (pose === "purple_sofa") {
    const asp = PURPLE_POSES.purple_sofa.aspect;
    return {
      cx: (0.222 - 0.5) * asp,
      cyTop: 0.1600 - 0.5,
      cxLeft: (0.103 - 0.5) * asp,
      cxRight: (0.340 - 0.5) * asp,
      cyFace: 0.262 - 0.5
    };
  }
  if (pose === "purple_kneel") {
    return {
      cx: (0.520 - 0.5) * ASPECT,
      cyTop: 0.1042 - 0.5,
      cxLeft: (0.340 - 0.5) * ASPECT,
      cxRight: (0.701 - 0.5) * ASPECT,
      cyFace: 0.204 - 0.5
    };
  }
  if (pose === "purple_floor") {
    return {
      cx: (0.352 - 0.5) * ASPECT,
      cyTop: 0.1168 - 0.5,
      cxLeft: (0.189 - 0.5) * ASPECT,
      cxRight: (0.471 - 0.5) * ASPECT,
      cyFace: 0.210 - 0.5
    };
  }
  return {
    cx: (0.499 - 0.5) * ASPECT,
    cyTop: 0.0662 - 0.5,
    cxLeft: (0.365 - 0.5) * ASPECT,
    cxRight: (0.614 - 0.5) * ASPECT,
    cyFace: 0.160 - 0.5
  };
}

function updateSpeechBubblePosition(layout = lastStageLayout, force = false) {
  if (!layout || !subtitleBar.textContent) return;
  if (!force && !subtitleBar.classList.contains("visible")) return;

  const { w, h, dpr, offsetX, offsetY, scale } = layout;
  const stageW = w / dpr;
  const stageH = h / dpr;
  const bw = subtitleBar.offsetWidth;
  const bh = subtitleBar.offsetHeight;
  if (bw <= 0 || bh <= 0) return;

  const a = getPoseHeadBubbleAnchor(state.pose);
  const headX = (a.cx * scale + offsetX) / dpr;
  const headTopY = (a.cyTop * scale + offsetY) / dpr;
  const headLeftX = (a.cxLeft * scale + offsetX) / dpr;
  const headRightX = (a.cxRight * scale + offsetX) / dpr;
  const faceY = (a.cyFace * scale + offsetY) / dpr;

  const sidePad = 14;
  const gapAboveHead = 14;
  const minTopEdge = 6;
  const desiredTop = headTopY - gapAboveHead - bh;

  let topBarBottom = 56;
  let brandRight = sidePad;
  let actionsLeft = stageW - sidePad;
  if (topBrandEl && topActionsEl) {
    const wrapRect = stageWrap.getBoundingClientRect();
    const bRect = topBrandEl.getBoundingClientRect();
    const aRect = topActionsEl.getBoundingClientRect();
    topBarBottom = Math.max(bRect.bottom, aRect.bottom) - wrapRect.top;
    brandRight = (bRect.right - wrapRect.left) + 12;
    actionsLeft = (aRect.left - wrapRect.left) - 12;
  }

  let placement = "top";
  let left = 0;
  let top = 0;
  let tailPos = bw * 0.5;

  if (desiredTop >= minTopEdge) {
    top = desiredTop;
    let minLeft = sidePad;
    let maxLeft = Math.max(sidePad, stageW - sidePad - bw);
    // Avoid overlapping .brand / .top-actions if bubble sits vertically in top-bar band
    if (top < topBarBottom + 6 && (actionsLeft - brandRight) >= bw) {
      minLeft = Math.max(minLeft, brandRight);
      maxLeft = Math.min(maxLeft, actionsLeft - bw);
    }
    left = Math.max(minLeft, Math.min(maxLeft, headX - bw * 0.5));
    tailPos = Math.max(16, Math.min(bw - 16, headX - left));
  } else {
    // Head is zoomed/panned near top edge: flip beside head so it never covers the face
    const spaceRight = (stageW - sidePad) - (headRightX + 16);
    const spaceLeft = (headLeftX - 16) - sidePad;
    if (spaceRight >= bw || spaceRight >= spaceLeft) {
      placement = "right";
      left = Math.min(stageW - sidePad - bw, Math.max(sidePad, headRightX + 16));
    } else {
      placement = "left";
      left = Math.max(sidePad, Math.min(stageW - sidePad - bw, headLeftX - 16 - bw));
    }
    const targetTop = Math.max(headTopY + 12, faceY - bh * 0.5);
    top = Math.max(topBarBottom + 10, Math.min(stageH - bh - 56, targetTop));
    tailPos = Math.max(14, Math.min(bh - 14, faceY - top));
  }

  left = Math.round(left * 2) * 0.5;
  top = Math.round(top * 2) * 0.5;
  tailPos = Math.round(tailPos * 2) * 0.5;

  if (
    force ||
    placement !== lastBubbleCache.placement ||
    Math.abs(left - lastBubbleCache.left) >= 0.5 ||
    Math.abs(top - lastBubbleCache.top) >= 0.5 ||
    Math.abs(tailPos - lastBubbleCache.tail) >= 0.5
  ) {
    subtitleBar.dataset.placement = placement;
    subtitleBar.style.left = `${left}px`;
    subtitleBar.style.top = `${top}px`;
    if (placement === "top") {
      subtitleBar.style.setProperty("--tail-x", `${tailPos}px`);
    } else {
      subtitleBar.style.setProperty("--tail-y", `${tailPos}px`);
    }
    lastBubbleCache = { left, top, placement, tail: tailPos };
  }
}

// Text-driven Lip-Sync & Web Speech TTS engine (calm executive cadence!)
const NORMAL_LINES = [
  "报告放桌上，没事就可以出去了。",
  "这点小事，还需要我亲自再教一遍吗？",
  "看够了吗？今天的方案可还没交。"
];
const HEAD_LINES = [
  "别乱摸我头发嘛，弄乱你赔喔。",
  "干嘛摸头啦，把我当小女生哄喔。",
  "手拿开啦，发型弄乱会生气的喔。"
];
const SCOLD_LINES = [
  "手这么不乖，上班时间也敢乱碰喔。",
  "眼睛往哪看呢，再乱碰今晚别想走喔。",
  "轻一点嘛，胆子真是越来越大了啦。"
];
const THIGH_LINES = [
  "干嘛啦，裙摆这里手还想往上摸喔。",
  "胆子好大呢，手再往上挪一寸试试嘛。",
  "上班时间动手动脚，这么不老实喔。"
];
const CALF_LINES = [
  "黑丝这么好看喔，眼睛都挪不开了啦。",
  "盯着我腿看半天，方案想出来没啦。",
  "挺诚实的嘛，光看不干活可不行喔。"
];
const FOOT_LINES = [
  "蹲这么低干嘛啦，帮我擦红底高跟鞋喔。",
  "别碰鞋跟嘛，踩到你手我不负责喔。",
  "连高跟鞋都不放过，真拿你没办法呢。"
];
const BAREFOOT_LINES = [
  "脱了高跟鞋，黑丝脚尖你也惦记喔。",
  "别乱挠脚心啦，小心我踢你喔。",
  "黑丝脚尖也敢碰，手真不老实呢。"
];
const SILVER_HEEL_LINES = [
  "这双银黑细高跟很尖喔，碰坏你赔啦。",
  "盯着我晃鞋尖看这么久，魂都要勾走啦。",
  "手放乖一点嘛，再碰鞋跟今晚别想走喔。"
];
const ARMPIT_LINES = [
  "别戳腋下嘛，那里最怕痒了啦。",
  "趁我抬胳膊偷袭，你故意的吧，坏死了啦。",
  "不要挠那里啦，再闹真的要生气喔。"
];
const GLASSES_LINES = [
  "别戳镜片嘛，留指纹你帮我擦喔。",
  "想摘我眼镜喔，没戴也看得清你呢。",
  "推眼镜我自己会啦，手拿远一点嘛。"
];
const EARRING_LINES = [
  "别拨耳环嘛，冰冰凉凉好痒了啦。",
  "离我耳朵这么近，呼吸都蹭过来啦。",
  "这对耳环很贵呢，扯坏拿你奖金赔喔。"
];
const FACE_LINES = [
  "干嘛戳我脸啦，把我当软柿子捏喔。",
  "手洗干净了没，就往我脸上凑嘛。",
  "再捏一下试试，今晚周报多写一点喔。"
];
const COLLARBONE_LINES = [
  "别碰锁骨嘛，那里最怕痒了啦。",
  "手凉凉的贴颈窝，故意让我起鸡皮疙瘩喔。",
  "锁骨也随便碰，越来越没规矩了啦。"
];
const HAND_LINES = [
  "拉我手干嘛啦，有事说事嘛。",
  "偷摸我手腕喔，最近胆子见长了啦。",
  "先把手松开嘛，现在还是上班时间呢。"
];
const FLOOR_HAND_LINES = [
  "我正撑着地呢，碰我手腕想看我摔喔。",
  "别戳我撑地的手啦，重心都要歪了啦。",
  "手拿开嘛，再捣乱我就压你身上喔。"
];
const WAIST_LINES = [
  "轻一点嘛，别碰腰，那里很痒了啦。",
  "干嘛掐我腰啦，检查我有没有胖喔。",
  "腰侧很敏感呢，再乱碰扣你绩效喔。"
];
const HIP_LINES = [
  "别往那里摸啦，裙子这么贴身呢。",
  "连上司那里也敢碰，胆子上天了啦。",
  "手放乖一点嘛，真不怕扣绩效喔。"
];
const NAVEL_LINES = [
  "干嘛戳肚脐啦，隔着衣服也很痒呢。",
  "小腹哪里能乱按嘛，像小朋友一样喔。",
  "突然点那里吓一跳，手拿开好不好。"
];
const GROIN_LINES = [
  "手往哪放呢，真的不想在公司干了啦。",
  "太过分了啦，再乱碰我要叫保安喔。",
  "胆子越来越大呢，手立刻拿开啦。"
];
const VOICE_MANIFEST = __VOICE_MANIFEST_JSON__;
let currentVoiceAudio = null;
let currentVoiceEnv = null;
const lineCursor = {
  normal: 0, head: 0, glasses: 0, earring: 0, face: 0, collarbone: 0,
  armpit: 0, bust: 0, hand: 0, floorHand: 0, waist: 0, hip: 0, navel: 0, groin: 0,
  thigh: 0, calf: 0, foot: 0, barefoot: 0, silverHeel: 0
};

function nextLine(bucket, list) {
  const idx = lineCursor[bucket] % list.length;
  const text = list[idx];
  lineCursor[bucket]++;
  return { text, voiceKey: bucket === "normal" ? null : `${bucket}_${idx}` };
}

// Compact zero-dependency Chinese AIUEO + bilabial/nasal viseme map (adapted from LangCore viseme.ts)
const VISEME_GROUPS = {
  // A: wide open jaw & broad lips
  A: "啊呀哈吧呢嘛啦哒吗哪看大加班方案报告再发拿打怕拉他她它下上把家花话怕差茶查抓刷滑卡恰怕爸妈咱哪那啥早好少老高到道找草扫抱爆考告叫要笑小巧表掉条聊跳猫包跑毛刀闹套扫长常场厂方放房防旁忙帮刚岗钢当党堂糖伤商赏尚汤躺王望忘网往光广黄皇装壮窗床爽双万完晚玩碗饭反烦翻满慢漫男难南蓝篮兰单担弹淡但谈叹弹干赶感敢刚汉汗喊看砍站占战暂赞散三山删衫善扇算酸转专赚传穿船端短段断团暖乱软关官观管馆欢换还环换算",
  // O: rounded open vowel
  O: "哦喔我桌多做作坐错措落洛罗螺萝过果国锅火货活或获伙破婆坡波播博薄莫摸磨魔末没默墨脖伯佛否走手受首守收售瘦口扣头透偷豆斗逗读狗够购构扣抠楼漏露肉柔周洲州舟昼抽愁丑臭收熟手修休秀袖优油友有又右幼由游邮犹犹尤牛扭留流刘柳六久九酒就旧救究求球秋丘洲东冬懂动冻洞同童统痛通中忠终钟重众种冲充虫宠松送宋公工功攻宫共供贡空控恐红宏洪虹农浓龙笼隆容荣融溶总纵宗踪从丛聪葱",
  // U: pursed narrow round vowel
  U: "出走不都部步布补捕普谱铺母木目幕牧墓夫服福富副父付负复妇府附腹吐土图途徒突秃度渡杜肚毒独读堵赌努怒路录陆露鹿炉芦鲁卢租足族阻组祖粗促醋苏素速诉塑肃猪主住注柱助煮筑驻初除处楚触储书树数术束述舒输叔熟暑鼠属如入乳辱儒居局举句巨拒具距聚俱剧据去区曲取趣驱屈趋需须虚许序叙绪续徐蓄屋五午武舞务物误雾悟勿无吴吾乌污呜涂朱珠株诸书熟胡虎护户互湖糊狐弧呼乎忽苦库裤枯哭古股鼓谷骨固故顾雇",
  // E: mid-open relaxed vowel
  E: "额饿恶扼呃呵喝禾河合盒何和核荷贺赫可克客刻课科棵颗颗得德的的地特策册测侧厕色涩瑟塞这着者浙折哲遮车扯彻撤舍社设涉射摄蛇热惹哥歌格阁隔革葛各割个么呢了着乐勒特得这那谁给黑美妹每梅煤媒霉北背被备辈杯碑悲飞非肥费废肺配培赔佩陪内累类泪雷蕾未味位卫为委围维微伟尾魏会回灰挥辉恢毁悔汇惠慧岁碎随遂虽追最罪醉嘴推退腿吹垂锤水税睡谁规归贵鬼轨桂跪亏愧窥对队兑堆",
  // I: narrow stretched smile vowel
  I: "一以已衣医依伊椅艺意异议易亿忆益义译亦翼你尼泥拟逆力立利丽例历励厉粒理里礼李离梨黎米密秘蜜迷谜眯比必笔币毕闭避壁臂皮批披疲脾啤屁地第底低敌滴迪递帝弟体替提题提踢啼梯你奇其期齐骑棋旗起企启气器弃汽泣契西希息吸稀昔惜洗喜戏系细隙机鸡基积绩击激极级急吉即集疾几己挤计记纪际季技既寄济继寂寄七妻欺漆期齐其奇起启气弃器汽泣知织枝肢芝只指纸止址至致制质治置智滞吃池迟持尺齿斥赤翅师诗施狮失湿十石时识实拾食史使始驶士世市示式事试势视饰室适释日是自字次刺此辞词瓷磁四思司丝私死寺似伺肆",
  // Bilabial/nasal initials that create a crisp pre-closure beat
  CLOSED: "闭不别没满么嘛帮抱表报本变边便步部白百办班半板拍怕派盘判旁跑配赔朋碰批皮片篇便平评破普妈马骂买卖满慢忙毛帽没美妹门们梦米密棉面民明命摸模墨某母木目发法翻烦反方房防放飞非肥费分份粉风封丰佛夫服福副父付负复妇嗯哼"
};

const VISEME_STYLE = {
  A: { open: 0.94, form: 0.72 },
  O: { open: 0.78, form: -0.68 },
  U: { open: 0.56, form: -0.92 },
  E: { open: 0.70, form: 0.44 },
  I: { open: 0.46, form: 0.88 }
};

function classifyCharViseme(ch, idx) {
  for (const key of ["A", "O", "U", "E", "I"]) {
    if (VISEME_GROUPS[key].includes(ch)) {
      return { ...VISEME_STYLE[key], closed: VISEME_GROUPS.CLOSED.includes(ch) };
    }
  }
  const lower = ch.toLowerCase();
  if ("ao".includes(lower)) return { ...VISEME_STYLE[lower === "a" ? "A" : "O"], closed: false };
  if ("uw".includes(lower)) return { ...VISEME_STYLE.U, closed: false };
  if ("ei".includes(lower)) return { ...VISEME_STYLE[lower === "e" ? "E" : "I"], closed: false };
  if ("bpmfv".includes(lower)) return { open: 0.52, form: 0.15, closed: true };
  if ("0123456789".includes(ch)) {
    const digMap = { "0": "I", "1": "I", "2": "E", "3": "A", "4": "I", "5": "U", "6": "U", "7": "I", "8": "A", "9": "O" };
    return { ...VISEME_STYLE[digMap[ch]], closed: false };
  }
  // Deterministic natural fallback across A/E/O/I so unknown chars still animate organically
  const cycle = ["E", "A", "O", "I", "U"];
  const code = ch.charCodeAt(0) + idx * 3;
  return { ...VISEME_STYLE[cycle[code % cycle.length]], closed: VISEME_GROUPS.CLOSED.includes(ch) };
}

function buildTimelineForText(text) {
  const tl = [];
  let cursor = 0.08;
  // Unhurried executive cadence with AIUEO vowel widths & crisp bilabial pre-closures
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (/[，,、；;]/.test(ch)) {
      cursor += 0.36;
    } else if (/[。！？!?.…—\s]/.test(ch)) {
      cursor += 0.24;
    } else {
      const v = classifyCharViseme(ch, i);
      const dur = 0.24 + ((i * 5) % 3) * 0.035;
      if (v.closed) cursor += 0.045;
      tl.push({ charIndex: i, start: cursor, end: cursor + dur, open: v.open, form: v.form });
      cursor += dur + 0.045;
    }
  }
  return { tl, totalDur: cursor + 0.22 };
}

function stopDemoVoiceAudio() {
  if (currentVoiceAudio) {
    try { currentVoiceAudio.pause(); } catch (_) {}
    currentVoiceAudio = null;
  }
  currentVoiceEnv = null;
}

function speakLine(input, explicitVoiceKey = null) {
  const rawText = typeof input === "string" ? input : (input && input.text) || "";
  const voiceKey = explicitVoiceKey || (input && typeof input === "object" ? input.voiceKey : null) || null;
  const clean = rawText.trim();
  if (!clean) return;
  stopDemoVoiceAudio();
  const { tl, totalDur } = buildTimelineForText(clean);
  const clip = voiceKey && VOICE_MANIFEST && VOICE_MANIFEST.clips ? VOICE_MANIFEST.clips[voiceKey] : null;
  if (clip && clip.dur > 0 && totalDur > 0) {
    const scale = clip.dur / totalDur;
    for (let i = 0; i < tl.length; i++) {
      tl[i].start *= scale;
      tl[i].end *= scale;
    }
    currentVoiceEnv = Array.isArray(clip.env) && clip.env.length > 0 ? clip.env : null;
    state.speechTotalDur = clip.dur + 0.14;
  } else {
    currentVoiceEnv = null;
    state.speechTotalDur = totalDur;
  }
  state.manualMouth = null; // Each new line takes back automatic lip-sync.
  state.speechTimeline = tl;
  state.speechStartT = performance.now() * 0.001;
  state.speechText = clean;
  subtitleBar.textContent = clean;
  updateSpeechBubblePosition(lastStageLayout, true);
  subtitleBar.classList.add("visible");

  if (state.voiceEnabled && voiceKey && clip) {
    try {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      const a = new Audio(`parts/voice/${voiceKey}.mp3`);
      a.volume = 0.96;
      currentVoiceAudio = a;
      a.onplay = () => {
        if (currentVoiceAudio !== a) return;
        state.speechStartT = performance.now() * 0.001;
      };
      a.onended = () => {
        if (currentVoiceAudio !== a) return;
        state.speechTotalDur = Math.min(state.speechTotalDur, performance.now() * 0.001 - state.speechStartT + 0.12);
        currentVoiceAudio = null;
      };
      a.play().catch(() => {});
      return;
    } catch (_) {}
  }

  // Browser TTS fallback for custom text input
  if (state.voiceEnabled && "speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(clean);
      u.lang = "zh-CN";
      u.rate = 0.84;
      u.pitch = 0.94;
      const voices = window.speechSynthesis.getVoices();
      const zhFemale = voices.find((v) => /zh/i.test(v.lang) && /Tingting|Mei-Jia|Xiaoxiao|Yating|Sinji/i.test(v.name))
        || voices.find((v) => /zh-CN/i.test(v.lang))
        || voices.find((v) => /zh/i.test(v.lang));
      if (zhFemale) u.voice = zhFemale;
      u.onstart = () => {
        if (state.speechTimeline !== tl) return;
        state.speechStartT = performance.now() * 0.001;
      };
      u.onboundary = (ev) => {
        if (state.speechTimeline !== tl) return;
        if (typeof ev.charIndex === "number") {
          const hit = tl.find((s) => s.charIndex >= ev.charIndex);
          if (hit) {
            state.speechStartT = performance.now() * 0.001 - hit.start;
          }
        }
      };
      u.onend = () => {
        if (state.speechTimeline !== tl) return;
        // Close lips gracefully right when voice finishes
        state.speechTotalDur = Math.min(state.speechTotalDur, performance.now() * 0.001 - state.speechStartT + 0.12);
      };
      window.speechSynthesis.speak(u);
    } catch (_) {}
  }
}

function triggerZoneReaction(zone, opts = {}) {
  const nowS = performance.now() * 0.001;
  state._debugLockExpr = false;
  state.exprType = zone;
  state.exprSide = typeof opts.side === "number" ? opts.side : (Math.random() > 0.5 ? 1 : -1);
  state.exprStartT = nowS;

  if (zone === "bust") {
    state.exprDur = 3.8;
    state.bustVY += 4.6;
    state.bustVX += state.exprSide * 2.1;
    state.hairVX += state.exprSide * 1.4;
    speakLine(nextLine("bust", SCOLD_LINES));
  } else if (zone === "head") {
    state.exprDur = 3.4;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.headDodgeVX += side * 22.0;
    state.headDodgeVY -= 10.0;
    state.hairVX += side * 2.4;
    state.hairTipVX += side * 1.8;
    speakLine(nextLine("head", HEAD_LINES));
  } else if (zone === "glasses") {
    state.exprDur = 3.3;
    state.blinkAnimT = 0;
    state.glassesGlintT = nowS;
    state.headDodgeVY -= 6.5;
    state.hairVX += state.exprSide * 0.8;
    speakLine(nextLine("glasses", GLASSES_LINES));
  } else if (zone === "earring") {
    state.exprDur = 3.5;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.earringVX += side * 15.0;
    state.headDodgeVX -= side * 15.0;
    state.hairVX -= side * 1.8;
    state.hairTipVX -= side * 1.4;
    speakLine(nextLine("earring", EARRING_LINES));
  } else if (zone === "face") {
    state.exprDur = 3.4;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.headDodgeVX -= side * 18.0;
    state.headDodgeVY -= 5.0;
    state.hairVX -= side * 1.6;
    speakLine(nextLine("face", FACE_LINES));
  } else if (zone === "collarbone") {
    state.exprDur = 3.5;
    state.blinkAnimT = 0;
    state.bustVY -= 1.8;
    state.headDodgeVX += state.exprSide * 11.0;
    state.headDodgeVY += 9.0;
    state.hairVX += state.exprSide * 1.3;
    speakLine(nextLine("collarbone", COLLARBONE_LINES));
  } else if (zone === "armpit") {
    state.exprDur = 3.6;
    state.blinkAnimT = 0;
    state.armpitShrugV += 8.8;
    state.bustVY += 2.2;
    state.bustVX -= 1.4;
    state.headDodgeVX -= 14.0;
    state.headDodgeVY += 7.0;
    state.hairVX -= 1.8;
    state.hairTipVX -= 1.5;
    speakLine(nextLine("armpit", ARMPIT_LINES));
  } else if (zone === "hand") {
    state.exprDur = 3.3;
    state.handFlinchV += opts.sub === "support" ? 9.5 : 7.2;
    state.hairVX += state.exprSide * 1.0;
    if (opts.sub === "support") {
      state.blinkAnimT = 0;
      state.bustVY += 2.0;
      state.headDodgeVY += 8.5;
      speakLine(nextLine("floorHand", FLOOR_HAND_LINES));
    } else {
      speakLine(nextLine("hand", HAND_LINES));
    }
  } else if (zone === "waist") {
    state.exprDur = 3.5;
    state.blinkAnimT = 0;
    state.hipRecoilV += state.exprSide * 6.8;
    state.navelTuckV += 4.2;
    state.bustVY -= 1.5;
    state.hairVX += state.exprSide * 1.4;
    speakLine(nextLine("waist", WAIST_LINES));
  } else if (zone === "hip") {
    state.exprDur = 3.8;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.hipRecoilV += side * 9.5;
    state.bustVY += 2.6;
    state.headDodgeVX += side * 10.0;
    state.hairVX += side * 1.9;
    state.hairTipVX += side * 1.5;
    speakLine(nextLine("hip", HIP_LINES));
  } else if (zone === "navel") {
    state.exprDur = 3.6;
    state.blinkAnimT = 0;
    state.navelTuckV += 9.2;
    state.hipRecoilV += state.exprSide * 4.5;
    state.bustVY += 2.0;
    state.headDodgeVY += 9.5;
    state.hairVX += state.exprSide * 1.2;
    speakLine(nextLine("navel", NAVEL_LINES));
  } else if (zone === "groin") {
    state.exprDur = 4.0;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.hipRecoilV += side * 10.5;
    state.navelTuckV += 6.5;
    state.bustVY += 3.4;
    state.headDodgeVY -= 14.0;
    state.hairVX += side * 2.2;
    state.hairTipVX += side * 1.8;
    speakLine(nextLine("groin", GROIN_LINES));
  } else if (zone === "thigh") {
    state.exprDur = 3.7;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.hipRecoilV += side * 7.2;
    state.bustVY += 2.4;
    state.headDodgeVY -= 12.0;
    state.hairVX += side * 1.6;
    speakLine(nextLine("thigh", THIGH_LINES));
  } else if (zone === "calf") {
    state.exprDur = 3.6;
    state.blinkAnimT = 0;
    const side = state.exprSide;
    state.calfSwayV += side * 5.8;
    state.hairVX += side * 1.1;
    speakLine(nextLine("calf", CALF_LINES));
  } else if (zone === "foot") {
    state.exprDur = 3.5;
    if (hasPoseFootAction()) {
      state.footTapAnimT = 0;
      state.footTapDouble = !isPurplePose();
    }
    state.glanceDownUntil = nowS + 2.2;
    state.blinkAnimT = 0;
    if (state.pose === "purple_sofa" || state.pose === "purple_kneel") {
      speakLine(nextLine("barefoot", BAREFOOT_LINES));
    } else if (state.pose === "purple_floor") {
      speakLine(nextLine("silverHeel", SILVER_HEEL_LINES));
    } else {
      speakLine(nextLine("foot", FOOT_LINES));
    }
  }
}

function triggerBustScold() {
  triggerZoneReaction("bust");
}

function syncSlidersFromState() {
  slAngleX.value = state.angleX.toFixed(1);
  valAngleX.textContent = state.angleX.toFixed(1);
  slAngleY.value = state.angleY.toFixed(1);
  valAngleY.textContent = state.angleY.toFixed(1);
  slAngleZ.value = state.angleZ.toFixed(1);
  valAngleZ.textContent = state.angleZ.toFixed(1);
  slBlink.value = state.blink.toFixed(2);
  valBlink.textContent = state.blink.toFixed(2);
  slMouth.value = state.mouth.toFixed(2);
  valMouth.textContent = state.mouth.toFixed(2);
  slFoot.value = state.footTap.toFixed(2);
  valFoot.textContent = state.footTap.toFixed(2);
}

// Slider bindings (dragging switches to manual mode cleanly & updates readouts immediately)
[slAngleX, slAngleY, slAngleZ].forEach((sl) => {
  sl.addEventListener("input", () => {
    state.followMouse = false;
    chkFollow.checked = false;
    state.manualAngleX = parseFloat(slAngleX.value);
    state.manualAngleY = parseFloat(slAngleY.value);
    state.manualAngleZ = parseFloat(slAngleZ.value);
    valAngleX.textContent = state.manualAngleX.toFixed(1);
    valAngleY.textContent = state.manualAngleY.toFixed(1);
    valAngleZ.textContent = state.manualAngleZ.toFixed(1);
  });
});

slBlink.addEventListener("input", () => {
  state.autoIdle = false;
  chkAuto.checked = false;
  state.blinkAnimT = -1;
  state.manualBlink = parseFloat(slBlink.value);
  valBlink.textContent = state.manualBlink.toFixed(2);
});

slMouth.addEventListener("input", () => {
  state.manualMouth = parseFloat(slMouth.value);
  state.mouth = state.manualMouth;
  valMouth.textContent = state.manualMouth.toFixed(2);
});

chkVoice.addEventListener("change", () => {
  state.voiceEnabled = chkVoice.checked;
  if (!state.voiceEnabled) {
    stopDemoVoiceAudio();
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }
});

chkShowZones.addEventListener("change", () => {
  state.showZones = chkShowZones.checked;
  zoneCanvas.classList.toggle("visible", state.showZones);
});

slFoot.addEventListener("input", () => {
  state.footTapAnimT = -1;
  state.autoIdle = false;
  chkAuto.checked = false;
  state.manualFoot = parseFloat(slFoot.value);
  valFoot.textContent = state.manualFoot.toFixed(2);
});

slPhysics.addEventListener("input", () => {
  state.physicsScale = parseFloat(slPhysics.value);
  valPhysics.textContent = state.physicsScale.toFixed(2);
});

chkFollow.addEventListener("change", () => {
  state.followMouse = chkFollow.checked;
});

chkAuto.addEventListener("change", () => {
  state.autoIdle = chkAuto.checked;
});

// Pose & View buttons
const poseCrossed = document.getElementById("poseCrossed");
const poseStandard = document.getElementById("poseStandard");
const poseSitting = document.getElementById("poseSitting");
const posePurpleSofa = document.getElementById("posePurpleSofa");
const posePurpleKneel = document.getElementById("posePurpleKneel");
const posePurpleFloor = document.getElementById("posePurpleFloor");
const btnFootTap = document.getElementById("btnFootTap");
const lblFootSlider = document.getElementById("lblFootSlider");
const footSliderRow = document.getElementById("footSliderRow");
const stageHint = document.getElementById("stageHint");

const POSE_UI_META = {
  crossed: {
    btn: "",
    slider: "",
    hint: "抱胸站姿：点发顶 · 眼镜 · 脸颊 · 锁骨 · 胸口 · 抱胸手 · 腰部 · 肚脐 · 臀部 · 裆部 · 大腿 · 小腿 · 红底高跟"
  },
  standard: {
    btn: "",
    slider: "",
    hint: "标准站姿：点发顶 · 眼镜 · 脸颊 · 锁骨 · 胸口 · 双手 · 腰部 · 肚脐 · 臀部 · 裆部 · 大腿 · 小腿 · 红底高跟"
  },
  sitting: {
    btn: "翘腿荡鞋",
    slider: "翘腿荡鞋 (Leg Sway)",
    hint: "高管坐姿：点发顶 · 眼镜 · 脸颊 · 锁骨 · 胸口 · 扶手/搭腿手 · 腰部 · 臀部 · 黑丝大腿 · 小腿 · 红底高跟"
  },
  purple_sofa: {
    btn: "足尖轻勾",
    slider: "足尖轻勾 (Barefoot Curl)",
    hint: "紫裙·靠沙发：点发顶 · 耳环 · 脸颊 · 锁骨 · 胸口 · 抱膝手 · 腰部 · 臀部 · 黑丝大腿 · 小腿 · 裸足脚尖"
  },
  purple_kneel: {
    btn: "反弓撩发",
    slider: "反弓撩发 (Arch & Hair)",
    hint: "紫裙·跪地：点发顶 · 耳环 · 脸颊 · 锁骨 · 腋下 · 搭肩手 · 胸口 · 腰部 · 肚脐 · 臀部 · 裆部 · 大腿 · 小腿 · 脚尖"
  },
  purple_floor: {
    btn: "交叠晃鞋",
    slider: "交叠晃鞋 (Heel Sway)",
    hint: "紫裙·坐地：点发顶 · 耳环 · 脸颊 · 锁骨 · 撑地/抚颈手 · 胸口 · 腰部 · 肚脐 · 臀部 · 裆部 · 大腿 · 小腿 · 银黑高跟"
  }
};

// Single source of truth for per-pose click hit-zones (ordered by priority; also powers the optional zone overlay!)
const ZONE_COLORS = {
  head: "#815C94", glasses: "#4F6D8A", earring: "#A85D82", face: "#C66B7A",
  collarbone: "#B5785B", armpit: "#C85A6E", bust: "#B84C6F", hand: "#5B8278",
  waist: "#8E6F4E", hip: "#B25078", navel: "#C46248", groin: "#A63D55",
  thigh: "#6B5B8E", calf: "#5A6F8C", foot: "#7B4B6A"
};

const POSE_HIT_ZONES = {
  crossed: [
    { zone: "glasses", label: "眼镜", rects: [[0.425, 0.132, 0.575, 0.165]] },
    { zone: "face", label: "脸颊", rects: [[0.435, 0.165, 0.565, 0.200]] },
    { zone: "head", label: "发顶", labelUV: [0.50, 0.085], rects: [[0.355, 0.062, 0.635, 0.215]] },
    { zone: "collarbone", label: "锁骨", rects: [[0.425, 0.200, 0.575, 0.262]] },
    { zone: "hand", label: "抱胸手", rects: [[0.310, 0.348, 0.688, 0.398], [0.305, 0.315, 0.375, 0.355]] },
    { zone: "bust", label: "胸口", rects: [[0.350, 0.262, 0.650, 0.352]] },
    { zone: "navel", label: "肚脐", rects: [[0.450, 0.412, 0.550, 0.482]] },
    { zone: "groin", label: "裆部", rects: [[0.435, 0.482, 0.565, 0.592]] },
    { zone: "waist", label: "腰部", labelUV: [0.388, 0.436], rects: [[0.365, 0.388, 0.635, 0.414], [0.325, 0.412, 0.450, 0.460], [0.550, 0.412, 0.675, 0.460]] },
    { zone: "hip", label: "臀部", labelUV: [0.625, 0.506], rects: [[0.305, 0.460, 0.435, 0.555], [0.565, 0.460, 0.692, 0.555]] },
    { zone: "foot", label: "高跟鞋", rects: [[0.395, 0.895, 0.730, 0.990]] },
    { zone: "calf", label: "小腿", rects: [[0.365, 0.680, 0.705, 0.895]] },
    { zone: "thigh", label: "大腿", labelUV: [0.372, 0.618], rects: [[0.305, 0.555, 0.692, 0.680]] }
  ],
  standard: [
    { zone: "glasses", label: "眼镜", rects: [[0.425, 0.132, 0.575, 0.165]] },
    { zone: "face", label: "脸颊", rects: [[0.435, 0.165, 0.565, 0.200]] },
    { zone: "head", label: "发顶", labelUV: [0.50, 0.085], rects: [[0.355, 0.062, 0.635, 0.215]] },
    { zone: "collarbone", label: "锁骨", rects: [[0.425, 0.200, 0.575, 0.262]] },
    { zone: "hand", label: "手部", rects: [[0.225, 0.405, 0.320, 0.565], [0.680, 0.405, 0.775, 0.565]] },
    { zone: "bust", label: "胸口", rects: [[0.345, 0.262, 0.655, 0.372]] },
    { zone: "navel", label: "肚脐", rects: [[0.450, 0.408, 0.550, 0.482]] },
    { zone: "groin", label: "裆部", rects: [[0.435, 0.482, 0.565, 0.592]] },
    { zone: "waist", label: "腰部", labelUV: [0.388, 0.434], rects: [[0.375, 0.372, 0.625, 0.410], [0.325, 0.408, 0.450, 0.460], [0.550, 0.408, 0.675, 0.460]] },
    { zone: "hip", label: "臀部", labelUV: [0.625, 0.506], rects: [[0.305, 0.460, 0.435, 0.555], [0.565, 0.460, 0.692, 0.555]] },
    { zone: "foot", label: "高跟鞋", rects: [[0.395, 0.895, 0.605, 0.985]] },
    { zone: "calf", label: "小腿", rects: [[0.365, 0.680, 0.635, 0.895]] },
    { zone: "thigh", label: "大腿", labelUV: [0.372, 0.618], rects: [[0.305, 0.555, 0.692, 0.680]] }
  ],
  sitting: [
    { zone: "glasses", label: "眼镜", rects: [[0.615, 0.172, 0.738, 0.202]] },
    { zone: "face", label: "脸颊", rects: [[0.620, 0.202, 0.732, 0.238]] },
    { zone: "head", label: "发顶", labelUV: [0.675, 0.125], rects: [[0.550, 0.105, 0.785, 0.252]] },
    { zone: "collarbone", label: "锁骨", rects: [[0.600, 0.238, 0.742, 0.295]] },
    { zone: "hand", label: "手部", rects: [[0.220, 0.388, 0.385, 0.495], [0.565, 0.408, 0.735, 0.452]] },
    { zone: "bust", label: "胸口", rects: [[0.495, 0.295, 0.790, 0.388]] },
    { zone: "waist", label: "腰部", rects: [[0.510, 0.388, 0.755, 0.415]] },
    { zone: "hip", label: "臀部", rects: [[0.695, 0.440, 0.788, 0.558]] },
    { zone: "foot", label: "高跟鞋", rects: [[0.045, 0.695, 0.330, 0.840], [0.420, 0.855, 0.555, 0.968]] },
    { zone: "calf", label: "小腿", rects: [[0.160, 0.545, 0.425, 0.740], [0.415, 0.585, 0.565, 0.855]] },
    { zone: "thigh", label: "大腿", rects: [[0.345, 0.415, 0.750, 0.610]] }
  ],
  purple_sofa: [
    { zone: "earring", label: "耳环", rects: [[0.168, 0.282, 0.208, 0.342], [0.274, 0.248, 0.315, 0.315]] },
    { zone: "face", label: "脸颊", rects: [[0.180, 0.215, 0.282, 0.312]] },
    { zone: "head", label: "发顶", labelUV: [0.222, 0.178], rects: [[0.100, 0.158, 0.342, 0.345]] },
    { zone: "collarbone", label: "锁骨", rects: [[0.210, 0.312, 0.348, 0.388]] },
    { zone: "hand", label: "抱膝手", labelUV: [0.440, 0.506], polys: [[[0.145, 0.355], [0.220, 0.355], [0.355, 0.475], [0.585, 0.482], [0.625, 0.548], [0.320, 0.525], [0.155, 0.440]]] },
    { zone: "bust", label: "胸口", rects: [[0.245, 0.365, 0.472, 0.482]] },
    { zone: "waist", label: "腰部", rects: [[0.245, 0.508, 0.405, 0.585]] },
    { zone: "hip", label: "臀部", rects: [[0.252, 0.585, 0.435, 0.705]] },
    { zone: "foot", label: "脚尖", rects: [[0.715, 0.615, 0.975, 0.735]] },
    { zone: "calf", label: "小腿", polys: [[[0.560, 0.380], [0.700, 0.375], [0.915, 0.630], [0.750, 0.665], [0.575, 0.480]]] },
    { zone: "thigh", label: "大腿", labelUV: [0.510, 0.585], rects: [[0.385, 0.370, 0.655, 0.680]] }
  ],
  purple_kneel: [
    { zone: "earring", label: "耳环", rects: [[0.412, 0.215, 0.455, 0.280], [0.560, 0.232, 0.605, 0.295]] },
    { zone: "face", label: "脸颊", rects: [[0.432, 0.155, 0.580, 0.265]] },
    { zone: "armpit", label: "腋下", polys: [[[0.575, 0.285], [0.760, 0.285], [0.643, 0.415], [0.575, 0.415]]] },
    { zone: "head", label: "发顶", labelUV: [0.520, 0.125], rects: [[0.338, 0.102, 0.688, 0.285]] },
    { zone: "hand", label: "搭肩手", rects: [[0.205, 0.295, 0.418, 0.365]] },
    { zone: "collarbone", label: "锁骨", rects: [[0.418, 0.265, 0.572, 0.345]] },
    { zone: "bust", label: "胸口", rects: [[0.205, 0.345, 0.575, 0.480]] },
    { zone: "navel", label: "肚脐", rects: [[0.368, 0.525, 0.468, 0.600]] },
    { zone: "groin", label: "裆部", rects: [[0.320, 0.600, 0.515, 0.682]] },
    { zone: "waist", label: "腰部", labelUV: [0.538, 0.520], rects: [[0.300, 0.480, 0.605, 0.528], [0.468, 0.528, 0.648, 0.568], [0.320, 0.528, 0.368, 0.595]] },
    { zone: "hip", label: "臀部", labelUV: [0.655, 0.650], polys: [[[0.490, 0.568], [0.665, 0.565], [0.762, 0.635], [0.750, 0.705], [0.620, 0.765], [0.560, 0.745], [0.550, 0.665], [0.505, 0.615]]] },
    { zone: "foot", label: "脚尖", rects: [[0.715, 0.785, 0.960, 0.905]] },
    { zone: "thigh", label: "大腿", polys: [[[0.140, 0.680], [0.565, 0.665], [0.575, 0.825], [0.115, 0.855]]] },
    { zone: "calf", label: "小腿", rects: [[0.105, 0.815, 0.720, 0.935]] }
  ],
  purple_floor: [
    { zone: "earring", label: "耳环", rects: [[0.262, 0.215, 0.305, 0.270], [0.395, 0.228, 0.432, 0.282]] },
    { zone: "face", label: "脸颊", rects: [[0.295, 0.165, 0.422, 0.260]] },
    { zone: "head", label: "发顶", labelUV: [0.352, 0.136], rects: [[0.190, 0.115, 0.472, 0.282]] },
    { zone: "hand", label: "撑地手", sub: "support", rects: [[0.035, 0.455, 0.235, 0.620]] },
    { zone: "hand", label: "抚颈手", rects: [[0.425, 0.225, 0.575, 0.282]] },
    { zone: "collarbone", label: "锁骨", rects: [[0.280, 0.260, 0.425, 0.332]] },
    { zone: "bust", label: "胸口", rects: [[0.172, 0.315, 0.512, 0.435]] },
    { zone: "navel", label: "肚脐", rects: [[0.338, 0.458, 0.442, 0.522]] },
    { zone: "groin", label: "裆部", rects: [[0.305, 0.522, 0.432, 0.605]] },
    { zone: "waist", label: "腰部", labelUV: [0.495, 0.466], rects: [[0.265, 0.432, 0.555, 0.462], [0.280, 0.458, 0.338, 0.522], [0.442, 0.458, 0.562, 0.502]] },
    { zone: "hip", label: "臀部", labelUV: [0.652, 0.536], polys: [[[0.555, 0.462], [0.655, 0.470], [0.728, 0.535], [0.718, 0.605], [0.640, 0.615], [0.612, 0.545], [0.565, 0.498]]] },
    { zone: "foot", label: "高跟鞋", rects: [[0.765, 0.650, 0.978, 0.755], [0.785, 0.780, 0.962, 0.935]] },
    { zone: "calf", label: "小腿", polys: [[[0.495, 0.640], [0.640, 0.610], [0.865, 0.785], [0.765, 0.855], [0.510, 0.720]]] },
    { zone: "thigh", label: "大腿", labelUV: [0.495, 0.595], rects: [[0.240, 0.495, 0.655, 0.725]] }
  ]
};

function pointInPoly(u, v, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1];
    const xj = poly[j][0], yj = poly[j][1];
    if (((yi > v) !== (yj > v)) && (u < (xj - xi) * (v - yi) / ((yj - yi) || 1e-9) + xi)) {
      inside = !inside;
    }
  }
  return inside;
}

function hitTestPoseZone(pose, u, v) {
  const list = POSE_HIT_ZONES[pose] || POSE_HIT_ZONES.crossed;
  for (const item of list) {
    if (item.rects) {
      for (const r of item.rects) {
        if (u >= r[0] && u <= r[2] && v >= r[1] && v <= r[3]) return item;
      }
    }
    if (item.polys) {
      for (const p of item.polys) {
        if (pointInPoly(u, v, p)) return item;
      }
    }
  }
  return null;
}

function drawZoneOverlay(w, h, dpr, offsetX, offsetY, scale) {
  if (!state.showZones) return;
  if (zoneCanvas.width !== w || zoneCanvas.height !== h) {
    zoneCanvas.width = w;
    zoneCanvas.height = h;
  }
  zoneCtx.clearRect(0, 0, w, h);
  const asp = getActiveAspect();
  const toXY = (u, v) => [(u - 0.5) * asp * scale + offsetX, (v - 0.5) * scale + offsetY];
  const list = POSE_HIT_ZONES[state.pose] || POSE_HIT_ZONES.crossed;
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";

  // Draw broad zones first so fine high-priority zones sit crisp on top
  for (let idx = list.length - 1; idx >= 0; idx--) {
    const item = list[idx];
    const col = ZONE_COLORS[item.zone] || "#815C94";
    zoneCtx.save();
    zoneCtx.strokeStyle = col;
    zoneCtx.fillStyle = col + (isDark ? "30" : "24");
    zoneCtx.lineWidth = Math.max(1.25, 1.4 * dpr);

    let labelX = 0, labelY = 0, hasLabel = false;
    if (item.rects) {
      for (const r of item.rects) {
        const [x0, y0] = toXY(r[0], r[1]);
        const [x1, y1] = toXY(r[2], r[3]);
        zoneCtx.fillRect(x0, y0, x1 - x0, y1 - y0);
        zoneCtx.strokeRect(x0, y0, x1 - x0, y1 - y0);
        if (!hasLabel) {
          labelX = (x0 + x1) * 0.5;
          labelY = (y0 + y1) * 0.5;
          hasLabel = true;
        }
      }
    }
    if (item.polys) {
      for (const p of item.polys) {
        zoneCtx.beginPath();
        let sx = 0, sy = 0;
        p.forEach(([pu, pv], pi) => {
          const [px, py] = toXY(pu, pv);
          sx += px; sy += py;
          if (pi === 0) zoneCtx.moveTo(px, py);
          else zoneCtx.lineTo(px, py);
        });
        zoneCtx.closePath();
        zoneCtx.fill();
        zoneCtx.stroke();
        if (!hasLabel && p.length) {
          labelX = sx / p.length;
          labelY = sy / p.length;
          hasLabel = true;
        }
      }
    }
    if (item.labelUV) {
      [labelX, labelY] = toXY(item.labelUV[0], item.labelUV[1]);
      hasLabel = true;
    }
    if (hasLabel) {
      const fontSize = Math.round(11 * dpr);
      zoneCtx.font = `600 ${fontSize}px -apple-system, "PingFang SC", sans-serif`;
      const tw = zoneCtx.measureText(item.label).width;
      const padX = 5 * dpr, padY = 2.5 * dpr;
      const bx = labelX - tw * 0.5 - padX;
      const by = labelY - fontSize * 0.55 - padY;
      const bw = tw + padX * 2;
      const bh = fontSize + padY * 2;
      zoneCtx.fillStyle = isDark ? "rgba(48, 22, 28, 0.86)" : "rgba(251, 238, 226, 0.90)";
      zoneCtx.fillRect(bx, by, bw, bh);
      zoneCtx.strokeStyle = col;
      zoneCtx.lineWidth = 1 * dpr;
      zoneCtx.strokeRect(bx, by, bw, bh);
      zoneCtx.fillStyle = isDark ? "#EDE3E7" : "#36282B";
      zoneCtx.textAlign = "center";
      zoneCtx.textBaseline = "middle";
      zoneCtx.fillText(item.label, labelX, labelY);
    }
    zoneCtx.restore();
  }
}

function setPose(pose) {
  state.pose = pose;
  state.footTapAnimT = -1;
  state.idleBeat = null;
  poseCrossed.classList.toggle("active", pose === "crossed");
  poseStandard.classList.toggle("active", pose === "standard");
  poseSitting.classList.toggle("active", pose === "sitting");
  posePurpleSofa.classList.toggle("active", pose === "purple_sofa");
  posePurpleKneel.classList.toggle("active", pose === "purple_kneel");
  posePurpleFloor.classList.toggle("active", pose === "purple_floor");

  const meta = POSE_UI_META[pose] || POSE_UI_META.crossed;
  const showFootAct = hasPoseFootAction(pose);
  btnFootTap.style.display = showFootAct ? "" : "none";
  footSliderRow.style.display = showFootAct ? "" : "none";
  if (showFootAct) {
    btnFootTap.textContent = meta.btn;
    lblFootSlider.textContent = meta.slider;
  } else {
    state.manualFoot = 0;
    state.footTap = 0;
  }
  stageHint.textContent = meta.hint;

  if (viewPortrait.classList.contains("active")) {
    setView("portrait");
  }
}

poseCrossed.addEventListener("click", () => setPose("crossed"));
poseStandard.addEventListener("click", () => setPose("standard"));
poseSitting.addEventListener("click", () => setPose("sitting"));
posePurpleSofa.addEventListener("click", () => setPose("purple_sofa"));
posePurpleKneel.addEventListener("click", () => setPose("purple_kneel"));
posePurpleFloor.addEventListener("click", () => setPose("purple_floor"));

const viewFull = document.getElementById("viewFull");
const viewPortrait = document.getElementById("viewPortrait");

function setView(mode) {
  viewFull.classList.toggle("active", mode === "full");
  viewPortrait.classList.toggle("active", mode === "portrait");
  if (mode === "full") {
    state.zoomTarget = 1.0;
    state.panXTarget = 0;
    state.panYTarget = 0;
  } else if (state.pose === "sitting") {
    state.zoomTarget = 1.95;
    state.panXTarget = -0.14;
    state.panYTarget = 0.21;
  } else if (state.pose === "purple_sofa") {
    state.zoomTarget = 1.85;
    state.panXTarget = 0.16;
    state.panYTarget = 0.16;
  } else if (state.pose === "purple_kneel") {
    state.zoomTarget = 1.90;
    state.panXTarget = -0.02;
    state.panYTarget = 0.22;
  } else if (state.pose === "purple_floor") {
    state.zoomTarget = 1.90;
    state.panXTarget = 0.08;
    state.panYTarget = 0.22;
  } else {
    state.zoomTarget = 2.05;
    state.panXTarget = 0;
    state.panYTarget = 0.27; // focus smoothly on face + upper body
  }
}

viewFull.addEventListener("click", () => setView("full"));
viewPortrait.addEventListener("click", () => setView("portrait"));

// Mode buttons
const modeNormal = document.getElementById("modeNormal");
const modeExplode = document.getElementById("modeExplode");
const modeMesh = document.getElementById("modeMesh");

function setRenderMode(mode) {
  modeNormal.classList.toggle("active", mode === "normal");
  modeExplode.classList.toggle("active", mode === "explode");
  modeMesh.classList.toggle("active", mode === "mesh");
  state.explodeTarget = mode === "explode" ? 1 : 0;
  state.showMesh = mode === "mesh";
  explodeTags.classList.toggle("visible", mode === "explode");
  document.getElementById("stageHint").style.opacity = mode === "explode" ? "0" : "1";
  if (mode === "explode") {
    setView("full");
  }
}

modeNormal.addEventListener("click", () => setRenderMode("normal"));
modeExplode.addEventListener("click", () => setRenderMode("explode"));
modeMesh.addEventListener("click", () => setRenderMode("mesh"));

// Action buttons
document.getElementById("btnBlinkNow").addEventListener("click", () => {
  state.blinkAnimT = 0;
});

document.getElementById("btnSpeakDemo").addEventListener("click", () => {
  speakLine(nextLine("normal", NORMAL_LINES));
});

document.getElementById("btnSayCustom").addEventListener("click", () => {
  const val = txtSay.value.trim();
  speakLine(val || NORMAL_LINES[0]);
});

txtSay.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    const val = txtSay.value.trim();
    if (val) speakLine(val);
  }
});

document.getElementById("btnFootTap").addEventListener("click", () => {
  if (!hasPoseFootAction()) return;
  state.footTapAnimT = 0;
  state.footTapDouble = !isPurplePose();
});

document.getElementById("btnReset").addEventListener("click", () => {
  state.followMouse = true;
  state.autoIdle = true;
  chkFollow.checked = true;
  chkAuto.checked = true;
  state.manualAngleX = 0;
  state.manualAngleY = 0;
  state.manualAngleZ = 0;
  state.manualBlink = 0;
  state.manualMouth = 0;
  state.manualFoot = 0;
  state.manualGazeX = null;
  state.manualGazeY = null;
  state.speechStartT = -10;
  state.exprType = "none";
  state.exprStartT = -10;
  state.footTapAnimT = -1;
  subtitleBar.classList.remove("visible");
  stopDemoVoiceAudio();
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  state.physicsScale = 1.0;
  slPhysics.value = "1.0";
  valPhysics.textContent = "1.00";
  setRenderMode("normal");
  setView("full");
});

// Theme & sidebar toggle
const btnTheme = document.getElementById("btnTheme");
btnTheme.addEventListener("click", () => {
  const root = document.documentElement;
  const next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
  root.setAttribute("data-theme", next);
  btnTheme.textContent = next === "light" ? "深色舞台" : "浅色纸面";
});

const sidebar = document.getElementById("sidebar");
const btnTogglePanel = document.getElementById("btnTogglePanel");
btnTogglePanel.addEventListener("click", () => {
  const collapsed = sidebar.classList.toggle("collapsed");
  btnTogglePanel.textContent = collapsed ? "展开参数" : "收起面板";
});

// Pointer interaction on stage
let pointerDownPos = { x: 0, y: 0 };

window.addEventListener("mousemove", (e) => {
  const rect = stageWrap.getBoundingClientRect();
  const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
  const ny = ((e.clientY - rect.top) / rect.height) * 2 - 1;
  state.mouseX = Math.max(-1.2, Math.min(1.2, nx));
  state.mouseY = Math.max(-1.2, Math.min(1.2, ny));
  state.lastPointerMoveT = performance.now() * 0.001;

  if (state.isDragging) {
    const scale = Math.min(rect.height * 0.94, rect.width * 1.5) * state.zoom;
    state.panXTarget = state.dragPanX0 + (e.clientX - state.dragStartX) / scale;
    state.panYTarget = state.dragPanY0 + (e.clientY - state.dragStartY) / scale;
  }
});

stageWrap.addEventListener("mousedown", (e) => {
  if (e.target !== canvas) return;
  state.isDragging = true;
  pointerDownPos = { x: e.clientX, y: e.clientY };
  state.dragStartX = e.clientX;
  state.dragStartY = e.clientY;
  state.dragPanX0 = state.panXTarget;
  state.dragPanY0 = state.panYTarget;
});

window.addEventListener("mouseup", (e) => {
  if (!state.isDragging) return;
  state.isDragging = false;
  const dist = Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y);
  // Click (not drag) -> accurate UV-mapped hit test (works at ANY zoom/pan!)
  if (dist < 6 && e.target === canvas) {
    const rect = stageWrap.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.width;
    const h = canvas.height;
    const activeAsp = getActiveAspect();
    const baseScale = Math.min(h * 0.94, w * (activeAsp > 0.65 ? 1.18 : 1.48)) * state.zoom;
    const offsetX = w * 0.5 + state.panX * baseScale;
    const offsetY = h * 0.52 + state.panY * baseScale;

    const clickPxX = (e.clientX - rect.left) * dpr;
    const clickPxY = (e.clientY - rect.top) * dpr;
    const normX = (clickPxX - offsetX) / baseScale;
    const normY = (clickPxY - offsetY) / baseScale;
    const hitU = normX / activeAsp + 0.5;
    const hitV = normY + 0.5;
    const nowS = performance.now() * 0.001;

    const hit = hitTestPoseZone(state.pose, hitU, hitV);
    if (hit) {
      const side = hitU >= 0.5 ? 1 : -1;
      triggerZoneReaction(hit.zone, { side, sub: hit.sub });
    }
  }
});

stageWrap.addEventListener("wheel", (e) => {
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.12 : 0.89;
  state.zoomTarget = Math.max(0.75, Math.min(2.8, state.zoomTarget * factor));
}, { passive: false });

// Main render loop
let lastT = performance.now() * 0.001;
const prefersReduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function resizeCanvas() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.floor(stageWrap.clientWidth * dpr);
  const h = Math.floor(stageWrap.clientHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
    gl.viewport(0, 0, w, h);
  }
  return { w, h, dpr };
}

function updateExplodeTagPositions(w, h, dpr, offsetX, offsetY, scale, ex) {
  if (ex < 0.05) return;
  const toScreen = (cx, cy) => ({
    x: (cx * scale + offsetX) / dpr,
    y: (cy * scale + offsetY) / dpr
  });
  const setTag = (id, pt) => {
    const el = document.getElementById(id);
    el.style.left = `${pt.x}px`;
    el.style.top = `${pt.y}px`;
  };
  setTag("tagBody", toScreen(-0.34 * ex, -0.35));
  setTag("tagHead", toScreen(-0.02 * ex, -0.45));
  setTag("tagBlink", toScreen(0.26 * ex, -0.45));
  setTag("tagMouth", toScreen(0.46 * ex, -0.20));
  const purple = isPurplePose();
  document.getElementById("tagBody").textContent = purple ? "1. 紫裙补全躯干层" : "1. 补全躯干层";
  document.getElementById("tagHead").textContent = purple ? "2. 无眼紫发耳环头" : "2. 头部+发丝层";
  document.getElementById("tagBlink").textContent = purple ? "3. 果冻眼+闭眼层" : "3. 闭眼贴片层";
  document.getElementById("tagMouth").textContent = purple ? "4. 外圈锁死口型层" : "4. 张口贴片层";
}

// Physiological 4.2s breathing curve (32% inhale -> 10% hold -> 46% exhale -> 12% calm pause, adapted from Live2D Forge)
function physiologicalBreath(t) {
  const u = ((t / 4.2) % 1 + 1) % 1;
  if (u < 0.32) return smoothstep(0, 1, u / 0.32);
  if (u < 0.42) return 1.0 - 0.03 * ((u - 0.32) / 0.10);
  if (u < 0.88) return 0.97 * (1.0 - smoothstep(0, 1, (u - 0.42) / 0.46));
  return 0.0;
}

// Kim Mijung Executive Idle Micro-Beat Director (4 signature beats, yields cleanly during speech/drag/reactions)
function stepExecutiveDirector(now, dt, isSpeaking, exprEnv) {
  const out = { ax: 0, ay: 0, az: 0, gazeX: 0, gazeY: 0, browLift: 0, blinkAdd: 0, breathBoost: 0 };
  if (!state.autoIdle || prefersReduced) {
    state.idleBeat = null;
    return out;
  }
  const pointerActive = (now - state.lastPointerMoveT) < 1.8 || state.isDragging;
  if (!isSpeaking && exprEnv < 0.05 && !pointerActive && !state.idleBeat && now >= state.nextBeatT) {
    let kinds;
    if (state.pose === "purple_sofa") {
      kinds = ["sofa_languid_glance", "calm_sigh", "sofa_toe_curl", "aloof_glance"];
    } else if (state.pose === "purple_kneel") {
      kinds = ["kneel_haughty_gaze", "kneel_arch_caress", "calm_sigh", "aloof_glance"];
    } else if (state.pose === "purple_floor") {
      kinds = ["floor_sultry_smirk", "floor_heel_sway", "calm_sigh", "aloof_glance"];
    } else {
      kinds = ["executive_inspect", "aloof_glance", "calm_sigh", "heels_poise"];
    }
    const kind = kinds[Math.floor(Math.random() * kinds.length)];
    const dur = (kind === "calm_sigh" || kind === "kneel_arch_caress") ? 3.4 : (kind === "aloof_glance" ? 3.5 : 3.0);
    const side = Math.random() < 0.5 ? -1 : 1;
    state.idleBeat = { kind, t0: now, dur, side, triggeredTap: false, triggeredBlink: false };
    state.nextBeatT = now + dur + 6.0 + Math.random() * 5.0;
  }
  if (state.idleBeat && (isSpeaking || exprEnv > 0.1 || state.isDragging)) {
    state.idleBeat = null;
  }
  const b = state.idleBeat;
  if (!b) return out;
  const u = (now - b.t0) / b.dur;
  if (u >= 1.0) {
    state.idleBeat = null;
    return out;
  }
  const env = Math.pow(Math.sin(Math.PI * Math.max(0, Math.min(1, u))), 0.72);
  if (b.kind === "executive_inspect") {
    // Subtle sizing-up tilt + asymmetric executive brow raise + cool eye sweep
    out.az = b.side * 5.2 * env;
    out.ax = b.side * 4.5 * env;
    out.ay = 2.0 * env;
    out.gazeX = -b.side * 0.35 * env;
    out.browLift = 0.55 * env;
  } else if (b.kind === "aloof_glance") {
    // Glance aside calmly, then return with a composed blink
    if (u < 0.58) {
      const gEnv = smoothstep(0, 0.22, u) * (1.0 - smoothstep(0.42, 0.58, u));
      out.ax = b.side * 7.5 * gEnv;
      out.ay = -2.0 * gEnv;
      out.gazeX = b.side * 0.44 * gEnv;
      out.gazeY = -0.05 * gEnv;
    } else {
      if (!b.triggeredBlink && state.blinkAnimT < 0) {
        b.triggeredBlink = true;
        state.blinkAnimT = 0;
      }
      const rEnv = smoothstep(0.58, 0.78, u) * (1.0 - smoothstep(0.84, 1.0, u));
      out.az = -b.side * 2.5 * rEnv;
    }
  } else if (b.kind === "calm_sigh") {
    // Composed exhale: gentle chin dip, slow half-closed eye ease, deepened breath
    const sighClose = smoothstep(0.16, 0.38, u) * (1.0 - smoothstep(0.56, 0.78, u));
    out.ay = 4.2 * env;
    out.az = b.side * 2.2 * env;
    out.blinkAdd = sighClose * 0.72;
    out.breathBoost = 0.28 * env;
  } else if (b.kind === "heels_poise") {
    // Confident chin lift + stiletto heel tap + aloof side-eye (OL poses only!)
    out.ay = -3.2 * env;
    out.ax = b.side * 5.0 * env;
    out.gazeX = -b.side * 0.32 * env;
    out.gazeY = 0.16 * env;
    out.browLift = 0.30 * env;
    if (hasPoseFootAction() && !b.triggeredTap && u > 0.22 && state.footTapAnimT < 0) {
      b.triggeredTap = true;
      state.footTapAnimT = 0;
      state.footTapDouble = false;
    }
  } else if (b.kind === "sofa_languid_glance") {
    // Purple Sofa: lazy aristocratic tilt + slow dreamy half-blink
    out.az = b.side * 4.5 * env;
    out.ax = b.side * 4.0 * env;
    out.ay = 2.5 * env;
    out.gazeX = -b.side * 0.28 * env;
    out.blinkAdd = 0.32 * env;
  } else if (b.kind === "sofa_toe_curl") {
    // Purple Sofa: playful barefoot toe-curl + gentle glance toward feet (NO heel tap!)
    out.ay = 3.2 * env;
    out.ax = 5.5 * env;
    out.gazeX = 0.35 * env;
    out.gazeY = 0.22 * env;
    if (!b.triggeredTap && u > 0.18 && state.footTapAnimT < 0) {
      b.triggeredTap = true;
      state.footTapAnimT = 0;
      state.footTapDouble = false;
    }
  } else if (b.kind === "kneel_haughty_gaze") {
    // Purple Kneel: haughty chin-up bedroom gaze + deepened breath
    out.ay = -4.2 * env;
    out.az = b.side * 4.8 * env;
    out.gazeY = 0.22 * env;
    out.blinkAdd = 0.28 * env;
    out.breathBoost = 0.35 * env;
  } else if (b.kind === "kneel_arch_caress") {
    // Purple Kneel: sensual chest-arch + raised-arm hair-caress wave (NO heel tap!)
    out.ay = -2.8 * env;
    out.az = -3.6 * env;
    out.breathBoost = 0.45 * env;
    if (!b.triggeredTap && u > 0.16 && state.footTapAnimT < 0) {
      b.triggeredTap = true;
      state.footTapAnimT = 0;
      state.footTapDouble = false;
    }
  } else if (b.kind === "floor_sultry_smirk") {
    // Purple Floor: leaning side-tilt bedroom smirk
    out.az = 5.0 * env;
    out.ax = -4.5 * env;
    out.gazeX = 0.32 * env;
    out.blinkAdd = 0.24 * env;
  } else if (b.kind === "floor_heel_sway") {
    // Purple Floor: languid elevated silver-black stiletto sway + collarbone glide
    out.az = -3.8 * env;
    out.ay = -2.2 * env;
    out.gazeX = 0.26 * env;
    if (!b.triggeredTap && u > 0.18 && state.footTapAnimT < 0) {
      b.triggeredTap = true;
      state.footTapAnimT = 0;
      state.footTapDouble = false;
    }
  }
  return out;
}

function frame() {
  const now = performance.now() * 0.001;
  const dt = Math.min(0.05, Math.max(0.001, now - lastT));
  lastT = now;

  const { w, h, dpr } = resizeCanvas();

  // Smooth camera & explode
  const camLerp = 1 - Math.exp(-8.5 * dt);
  state.zoom += (state.zoomTarget - state.zoom) * camLerp;
  state.panX += (state.panXTarget - state.panX) * camLerp;
  state.panY += (state.panYTarget - state.panY) * camLerp;
  state.explode += (state.explodeTarget - state.explode) * (1 - Math.exp(-7.0 * dt));

  // Target head angles (speech nod, scolding alluring tilt, glance-down)
  const speakElapsed = now - state.speechStartT;
  const isSpeaking = speakElapsed >= 0 && speakElapsed < state.speechTotalDur;
  if (!isSpeaking && state.speechTotalDur > 0 && speakElapsed > state.speechTotalDur + 0.35) {
    subtitleBar.classList.remove("visible");
  }

  const exprElapsed = now - state.exprStartT;
  const exprEnv = (state.exprType !== "none" && exprElapsed >= 0 && exprElapsed < state.exprDur)
    ? (exprElapsed < 0.24 ? smoothstep(0, 0.24, exprElapsed) : 1.0 - smoothstep(state.exprDur - 0.65, state.exprDur, exprElapsed))
    : 0;
  if (!state._debugLockExpr) {
    const tBlush = state.exprType === "bust" ? exprEnv * 1.0
      : state.exprType === "groin" ? exprEnv * 1.0
      : state.exprType === "hip" ? exprEnv * 0.94
      : state.exprType === "armpit" ? exprEnv * 0.92
      : state.exprType === "thigh" ? exprEnv * 0.88
      : state.exprType === "navel" ? exprEnv * 0.86
      : state.exprType === "collarbone" ? exprEnv * 0.78
      : state.exprType === "waist" ? exprEnv * 0.72
      : state.exprType === "face" ? exprEnv * 0.65
      : state.exprType === "earring" ? exprEnv * 0.55
      : state.exprType === "hand" ? exprEnv * 0.38
      : state.exprType === "head" ? exprEnv * 0.32
      : state.exprType === "calf" ? exprEnv * 0.24
      : 0;
    const tScold = state.exprType === "bust" ? exprEnv
      : state.exprType === "hip" ? exprEnv * 0.78
      : state.exprType === "armpit" ? exprEnv * 0.65
      : state.exprType === "collarbone" ? exprEnv * 0.55
      : state.exprType === "groin" ? exprEnv * 0.50
      : state.exprType === "earring" ? exprEnv * 0.45
      : state.exprType === "glasses" ? exprEnv * 0.35
      : 0;
    const tSurprise = state.exprType === "thigh" ? exprEnv
      : state.exprType === "groin" ? exprEnv * 0.85
      : state.exprType === "navel" ? exprEnv * 0.75
      : state.exprType === "hip" ? exprEnv * 0.45
      : state.exprType === "waist" ? exprEnv * 0.45
      : 0;
    const tSmirk = state.exprType === "calf" ? exprEnv
      : state.exprType === "glasses" ? exprEnv * 0.70
      : state.exprType === "hand" ? exprEnv * 0.65
      : 0;
    const tCool = state.exprType === "foot" ? exprEnv : 0;
    const tPout = state.exprType === "head" ? exprEnv
      : state.exprType === "face" ? exprEnv * 0.80
      : state.exprType === "armpit" ? exprEnv * 0.55
      : state.exprType === "waist" ? exprEnv * 0.40
      : 0;
    const eLerp = 1 - Math.exp(-10.5 * dt);
    state.blush += (tBlush - state.blush) * (1 - Math.exp(-8 * dt));
    state.scoldSquint += (tScold - state.scoldSquint) * eLerp;
    state.surpriseWide += (tSurprise - state.surpriseWide) * eLerp;
    state.smirkBrow += (tSmirk - state.smirkBrow) * eLerp;
    state.coolGlance += (tCool - state.coolGlance) * eLerp;
    state.poutAnnoy += (tPout - state.poutAnnoy) * eLerp;
  }

  // Physiological 4.2s breath wave + Executive idle micro-beat director
  const beatOut = stepExecutiveDirector(now, dt, isSpeaking, exprEnv);
  const physBr = (state.autoIdle && !prefersReduced)
    ? Math.min(1.0, physiologicalBreath(now) + beatOut.breathBoost)
    : 0.5;
  state.breath += (physBr - state.breath) * (1 - Math.exp(-10.0 * dt));
  const targetIdleBrow = beatOut.browLift + (state.autoIdle && !prefersReduced ? Math.max(0, state.breath - 0.5) * 0.10 : 0);
  state.idleBrowLift += (targetIdleBrow - state.idleBrowLift) * (1 - Math.exp(-7.5 * dt));

  let tAX = state.manualAngleX;
  let tAY = state.manualAngleY;
  let tAZ = state.manualAngleZ;

  if (state.followMouse && !prefersReduced) {
    tAX = state.mouseX * 24.0 + Math.sin(now * 0.55) * 1.4;
    tAY = state.mouseY * 18.0 + Math.cos(now * 0.42) * 0.9 - (state.breath - 0.5) * 1.1;
    tAZ = state.mouseX * -7.5 + Math.sin(now * 0.48) * 0.9;
  }
  tAX += beatOut.ax;
  tAY += beatOut.ay;
  tAZ += beatOut.az;

  if (isSpeaking && !prefersReduced) {
    tAY += Math.sin(speakElapsed * 2.6) * 2.1;
    tAZ += Math.sin(speakElapsed * 1.5 + 0.5) * 1.8;
  }
  if (exprEnv > 0.01 && !prefersReduced) {
    if (state.exprType === "bust") {
      tAZ += exprEnv * 8.5;
      tAY += exprEnv * 6.5;
      tAX += exprEnv * -5.0;
    } else if (state.exprType === "head") {
      tAX += exprEnv * -7.0;
      tAY += exprEnv * -5.5;
      tAZ += exprEnv * -6.5;
    } else if (state.exprType === "glasses") {
      tAX += exprEnv * 3.0;
      tAY += exprEnv * -6.5;
      tAZ += exprEnv * 4.5;
    } else if (state.exprType === "earring") {
      tAX += exprEnv * -6.5 * state.exprSide;
      tAY += exprEnv * 3.0;
      tAZ += exprEnv * 8.5 * state.exprSide;
    } else if (state.exprType === "face") {
      tAX += exprEnv * -8.5 * state.exprSide;
      tAY += exprEnv * -2.5;
      tAZ += exprEnv * 6.0 * state.exprSide;
    } else if (state.exprType === "collarbone") {
      tAX += exprEnv * 5.5 * state.exprSide;
      tAY += exprEnv * 7.0;
      tAZ += exprEnv * -8.0 * state.exprSide;
    } else if (state.exprType === "armpit") {
      tAX += exprEnv * 8.5;
      tAY += exprEnv * 5.5;
      tAZ += exprEnv * -9.5;
    } else if (state.exprType === "hand") {
      tAX += exprEnv * 5.0 * state.exprSide;
      tAY += exprEnv * 6.0;
      tAZ += exprEnv * -5.0 * state.exprSide;
    } else if (state.exprType === "waist") {
      tAX += exprEnv * 6.0 * state.exprSide;
      tAY += exprEnv * 8.0;
      tAZ += exprEnv * -7.0 * state.exprSide;
    } else if (state.exprType === "hip") {
      tAX += exprEnv * 9.5 * state.exprSide;
      tAY += exprEnv * 4.5;
      tAZ += exprEnv * -7.5 * state.exprSide;
    } else if (state.exprType === "navel") {
      tAX += exprEnv * -4.0;
      tAY += exprEnv * 10.5;
      tAZ += exprEnv * 6.5;
    } else if (state.exprType === "groin") {
      tAX += exprEnv * 6.5 * state.exprSide;
      tAY += exprEnv * 13.0;
      tAZ += exprEnv * -7.5 * state.exprSide;
    } else if (state.exprType === "thigh") {
      tAX += exprEnv * 5.0;
      tAY += exprEnv * 11.5;
      tAZ += exprEnv * -5.5;
    } else if (state.exprType === "calf") {
      tAX += exprEnv * -6.5;
      tAY += exprEnv * 7.5;
      tAZ += exprEnv * 9.5;
    } else if (state.exprType === "foot") {
      tAX += exprEnv * 9.5;
      tAY += exprEnv * -4.0;
      tAZ += exprEnv * -6.0;
    }
  }
  if (now < state.glanceDownUntil && !prefersReduced && state.exprType !== "foot") {
    tAY += 9.5;
    tAZ -= 4.0;
  }
  tAX += state.headDodgeX;
  tAY += state.headDodgeY;

  const headLerp = 1 - Math.exp(-8.0 * dt);
  state.angleX += (tAX - state.angleX) * headLerp;
  state.angleY += (tAY - state.angleY) * headLerp;
  state.angleZ += (tAZ - state.angleZ) * headLerp;

  // Natural micro-saccades + pupil focus pulse + restrained binocular gaze tracking (anti-eye-roll!)
  if (state.autoIdle && !prefersReduced && now >= state.saccNextT) {
    const pointerActive = (now - state.lastPointerMoveT) < 1.8;
    const mag = pointerActive ? 0.08 : 0.18;
    state.saccTargetX = Math.random() < 0.35 ? 0 : (Math.random() * 2 - 1) * mag;
    state.saccTargetY = Math.random() < 0.45 ? 0 : (Math.random() * 2 - 1) * (mag * 0.40);
    state.pupilVel += (Math.random() - 0.5) * 0.30;
    state.saccNextT = now + 1.5 + Math.random() * 2.2;
  }
  const saccLerp = 1 - Math.exp(-24.0 * dt);
  state.saccX += (state.saccTargetX - state.saccX) * saccLerp;
  state.saccY += (state.saccTargetY - state.saccY) * saccLerp;
  // Subtle pupil focus spring (also contracts slightly when startled on thigh tap)
  const pupilTarget = state.surpriseWide > 0.1 ? -0.055 * state.surpriseWide : 0;
  state.pupilVel += ((pupilTarget - state.pupilPulse) * 38.0 - 7.5 * state.pupilVel) * dt;
  state.pupilPulse = Math.max(-0.08, Math.min(0.08, state.pupilPulse + state.pupilVel * dt));

  let tGazeX = state.manualGazeX !== null ? state.manualGazeX : (state.followMouse ? Math.max(-1.0, Math.min(1.0, state.mouseX * 0.85)) : (state.angleX / 30.0));
  let tGazeY = state.manualGazeY !== null ? state.manualGazeY : (state.followMouse ? Math.max(-0.75, Math.min(0.90, state.mouseY * 0.78)) : (state.angleY / 28.0));
  if (state.manualGazeX === null && !prefersReduced) {
    tGazeX += state.saccX + beatOut.gazeX;
    tGazeY += state.saccY + beatOut.gazeY;
    if (exprEnv > 0.05) {
      if (state.exprType === "bust") { tGazeX += 0.22 * exprEnv; tGazeY -= 0.12 * exprEnv; }
      else if (state.exprType === "glasses") { tGazeY -= 0.18 * exprEnv; }
      else if (state.exprType === "earring") { tGazeX += 0.38 * state.exprSide * exprEnv; tGazeY += 0.15 * exprEnv; }
      else if (state.exprType === "face") { tGazeX += 0.32 * state.exprSide * exprEnv; }
      else if (state.exprType === "collarbone") { tGazeY += 0.30 * exprEnv; }
      else if (state.exprType === "armpit") { tGazeX += 0.42 * exprEnv; tGazeY += 0.28 * exprEnv; }
      else if (state.exprType === "hand") { tGazeX += 0.25 * state.exprSide * exprEnv; tGazeY += 0.32 * exprEnv; }
      else if (state.exprType === "waist") { tGazeX += 0.24 * state.exprSide * exprEnv; tGazeY += 0.36 * exprEnv; }
      else if (state.exprType === "hip") { tGazeX += 0.46 * state.exprSide * exprEnv; tGazeY += 0.24 * exprEnv; }
      else if (state.exprType === "navel") { tGazeY += 0.45 * exprEnv; }
      else if (state.exprType === "groin") { tGazeY += 0.56 * exprEnv; }
      else if (state.exprType === "thigh") { tGazeY += 0.48 * exprEnv; }
      else if (state.exprType === "foot") { tGazeX -= 0.32 * exprEnv; tGazeY += 0.45 * exprEnv; }
      else if (state.exprType === "calf") { tGazeX += 0.28 * exprEnv; tGazeY += 0.24 * exprEnv; }
    }
  }
  tGazeX = Math.max(-1.0, Math.min(1.0, tGazeX));
  tGazeY = Math.max(-0.80, Math.min(1.0, tGazeY));
  const gazeLerp = 1 - Math.exp(-16.0 * dt);
  state.gazeX += (tGazeX - state.gazeX) * gazeLerp;
  state.gazeY += (tGazeY - state.gazeY) * gazeLerp;

  // Eye Jelly low-damping 2nd-order specular highlight spring (excited by gaze velocity + head turn!)
  const gVelX = (state.gazeX - state.prevGazeX) / dt;
  const gVelY = (state.gazeY - state.prevGazeY) / dt;
  state.prevGazeX = state.gazeX;
  state.prevGazeY = state.gazeY;
  const kJelly = 140.0, dJelly = 9.2;
  const jTargetX = Math.max(-1.2, Math.min(1.2, -gVelX * 0.065));
  const jTargetY = Math.max(-1.2, Math.min(1.2, -gVelY * 0.065));
  state.eyeJellyVX += ((jTargetX - state.eyeJellyX) * kJelly - state.eyeJellyVX * dJelly) * dt;
  state.eyeJellyVY += ((jTargetY - state.eyeJellyY) * kJelly - state.eyeJellyVY * dJelly) * dt;
  state.eyeJellyX += state.eyeJellyVX * dt;
  state.eyeJellyY += state.eyeJellyVY * dt;

  // Gentle organic stance weight shift across hips & legs
  const targetWS = (!prefersReduced)
    ? (state.followMouse ? state.mouseX * 0.45 : 0) + (state.autoIdle ? Math.sin(now * 0.65) * 0.35 : 0)
    : 0;
  state.weightShift += (targetWS - state.weightShift) * (1 - Math.exp(-3.2 * dt));

  // Natural blinking (real eyelid close + zero-ghosting closed-eye crossfade)
  let blinkVal = Math.max(state.manualBlink, beatOut.blinkAdd);
  if (state.autoIdle && !prefersReduced) {
    if (now >= state.nextBlinkAt && state.blinkAnimT < 0) {
      state.blinkAnimT = 0;
      state.nextBlinkAt = now + 2.8 + Math.random() * 3.4;
    }
  }
  if (state.blinkAnimT >= 0) {
    state.blinkAnimT += dt;
    const dur = 0.22;
    if (state.blinkAnimT >= dur) {
      state.blinkAnimT = -1;
    } else {
      const p = state.blinkAnimT / dur;
      const bCurve = p < 0.42 ? smoothstep(0, 0.42, p) : 1.0 - smoothstep(0.42, 1.0, p);
      blinkVal = Math.max(blinkVal, bCurve);
    }
  }
  state.blink += (blinkVal - state.blink) * (1 - Math.exp(-22 * dt));

  // Text-synchronized Lip-Sync (slow, composed character-by-character syllable rhythm!)
  let mouthTarget = state.manualMouth ?? 0;
  let formTarget = 0;
  if (isSpeaking && state.manualMouth === null) {
    let mMax = 0;
    for (let k = 0; k < state.speechTimeline.length; k++) {
      const seg = state.speechTimeline[k];
      if (speakElapsed >= seg.start && speakElapsed <= seg.end) {
        const u = (speakElapsed - seg.start) / (seg.end - seg.start);
        const env = u < 0.38 ? smoothstep(0, 0.38, u) : 1.0 - smoothstep(0.38, 1.0, u);
        const val = env * seg.open;
        if (val > mMax) {
          mMax = val;
          formTarget = seg.form;
        }
      }
    }
    if (currentVoiceEnv && currentVoiceEnv.length > 0) {
      const fps = (VOICE_MANIFEST && VOICE_MANIFEST.fps) || 30;
      const fi = speakElapsed * fps;
      const i0 = Math.floor(fi);
      if (i0 >= 0 && i0 < currentVoiceEnv.length) {
        const v0 = currentVoiceEnv[i0] / 100.0;
        const v1 = currentVoiceEnv[Math.min(i0 + 1, currentVoiceEnv.length - 1)] / 100.0;
        mouthTarget = Math.min(1.0, (v0 + (v1 - v0) * (fi - i0)) * 0.94);
      } else {
        mouthTarget = 0;
      }
    } else {
      mouthTarget = mMax;
    }
  }
  state.mouth += (mouthTarget - state.mouth) * (1 - Math.exp(-16 * dt));
  state.mouthForm += (formTarget - state.mouthForm) * (1 - Math.exp(-9 * dt));

  // Dedicated Bust, Hip-Recoil, Calf-Sway & Head-Dodge 2nd-order Spring-Dampers
  const kBust = 92.0, dBust = 5.4;
  state.bustVY += (-state.bustY * kBust - state.bustVY * dBust) * dt;
  state.bustVX += (-state.bustX * (kBust * 0.78) - state.bustVX * (dBust * 1.15)) * dt;
  state.bustY += state.bustVY * dt;
  state.bustX += state.bustVX * dt;

  const kHip = 110.0, dHip = 7.4;
  state.hipRecoilV += (-state.hipRecoil * kHip - state.hipRecoilV * dHip) * dt;
  state.hipRecoil += state.hipRecoilV * dt;

  const kCalf = 72.0, dCalf = 6.2;
  state.calfSwayV += (-state.calfSway * kCalf - state.calfSwayV * dCalf) * dt;
  state.calfSway += state.calfSwayV * dt;

  const kPit = 76.0, dPit = 6.2;
  state.armpitShrugV += (-state.armpitShrug * kPit - state.armpitShrugV * dPit) * dt;
  state.armpitShrug += state.armpitShrugV * dt;

  const kNav = 96.0, dNav = 7.0;
  state.navelTuckV += (-state.navelTuck * kNav - state.navelTuckV * dNav) * dt;
  state.navelTuck += state.navelTuckV * dt;

  const kHand = 82.0, dHand = 6.8;
  state.handFlinchV += (-state.handFlinch * kHand - state.handFlinchV * dHand) * dt;
  state.handFlinch += state.handFlinchV * dt;

  const kDodge = 85.0, dDodge = 9.5;
  state.headDodgeVX += (-state.headDodgeX * kDodge - state.headDodgeVX * dDodge) * dt;
  state.headDodgeVY += (-state.headDodgeY * kDodge - state.headDodgeVY * dDodge) * dt;
  state.headDodgeX += state.headDodgeVX * dt;
  state.headDodgeY += state.headDodgeVY * dt;

  // Pose-aware primary action timing (dangling leg sway on sitting; sensual smooth wave on purple poses; none on standing)
  let footTarget = hasPoseFootAction() ? state.manualFoot : 0;
  if (state.autoIdle && !prefersReduced && state.pose === "sitting") {
    if (now >= state.nextFootTapAt && state.footTapAnimT < 0) {
      state.footTapAnimT = 0;
      state.footTapDouble = Math.random() < 0.5;
      state.nextFootTapAt = now + 4.8 + Math.random() * 4.0;
    }
  }
  if (state.footTapAnimT >= 0) {
    state.footTapAnimT += dt;
    const isPurple = isPurplePose();
    const tapPeriod = isPurple
      ? (state.pose === "purple_kneel" ? 1.85 : state.pose === "purple_sofa" ? 1.45 : 1.35)
      : 0.58;
    const totalDur = (!isPurple && state.footTapDouble) ? tapPeriod * 2 : tapPeriod;
    if (state.footTapAnimT >= totalDur) {
      state.footTapAnimT = -1;
    } else {
      const p = (state.footTapAnimT % tapPeriod) / tapPeriod;
      if (isPurple) {
        // Silky bell-curve ease for barefoot toe-curl / arch-caress / languid stiletto sway
        footTarget = Math.max(footTarget, Math.pow(Math.sin(Math.PI * p), 0.85) * 0.96);
      } else {
        // Smooth toe lift, crisp downward tap impact onto floor
        const lift = p < 0.58 ? smoothstep(0, 0.58, p) : 1.0 - smoothstep(0.58, 0.88, p);
        footTarget = Math.max(footTarget, lift * 0.95);
      }
    }
  }
  state.footTap += (footTarget - state.footTap) * (1 - Math.exp((isPurplePose() ? -8.5 : -18) * dt));

  // 2nd-order Spring-Damper Physics driven by head velocity & gravity tilt
  const velX = (state.angleX - state.prevAngleX) / dt;
  const velY = (state.angleY - state.prevAngleY) / dt;
  const velZ = (state.angleZ - state.prevAngleZ) / dt;
  state.prevAngleX = state.angleX;
  state.prevAngleY = state.angleY;
  state.prevAngleZ = state.angleZ;

  // Stage 1: Mid-hair pendulum spring (follows gravity when head tilts + inertial trail on turn)
  const kHair = 52.0, dHair = 7.4;
  const gravitySway = (state.angleZ / 20.0) * 0.72;
  const inertiaX = -Math.max(-1.4, Math.min(1.4, velX * 0.012 - velZ * 0.016));
  const hairTargetX = Math.max(-1.5, Math.min(1.5, gravitySway + inertiaX));
  const hairTargetY = -Math.max(-1.0, Math.min(1.0, velY * 0.010));
  state.hairVX += ((hairTargetX - state.hairX) * kHair - state.hairVX * dHair) * dt;
  state.hairVY += ((hairTargetY - state.hairY) * kHair - state.hairVY * dHair) * dt;
  state.hairX += state.hairVX * dt;
  state.hairY += state.hairVY * dt;

  // Stage 2: Lower curl tip spring (slightly looser/delayed behind mid-hair -> organic S-curve follow-through!)
  const kTip = 34.0, dTip = 5.6;
  state.hairTipVX += ((state.hairX - state.hairTipX) * kTip - state.hairTipVX * dTip) * dt;
  state.hairTipX += state.hairTipVX * dt;

  // Dedicated low-damping pendulum spring for Purple Gown long silver tassel earrings!
  const kEar = 68.0, dEar = 4.6;
  const earTarget = Math.max(-1.4, Math.min(1.4,
    (state.angleZ / 20.0) * 0.92
    - Math.max(-1.2, Math.min(1.2, velX * 0.015 - velZ * 0.022))
    + (state.autoIdle && !prefersReduced ? Math.sin(state.hairBreezePhase * 1.45 + 0.6) * 0.14 : 0)
  ));
  state.earringVX += ((earTarget - state.earringX) * kEar - state.earringVX * dEar) * dt;
  state.earringX += state.earringVX * dt;

  if (state.autoIdle && !prefersReduced) {
    state.hairBreezePhase += dt;
    state.danglePhase += dt;
  }

  // Soft upper-body spring (subtle natural weight)
  const kBody = 44.0, dBody = 6.4;
  const bTargetX = -Math.max(-1.2, Math.min(1.2, velX * 0.010));
  const bTargetY = -Math.max(-1.2, Math.min(1.2, velY * 0.010));
  state.bounceVX += ((bTargetX - state.bounceX) * kBody - state.bounceVX * dBody) * dt;
  state.bounceVY += ((bTargetY - state.bounceY) * kBody - state.bounceVY * dBody) * dt;
  state.bounceX += state.bounceVX * dt;
  state.bounceY += state.bounceVY * dt;

  // Sync sliders smoothly when auto-driven
  if (state.followMouse || state.autoIdle || isSpeaking || state.footTapAnimT >= 0) {
    syncSlidersFromState();
  }

  // Render (clear Color + Hardware Stencil buffer every frame)
  gl.clearColor(0, 0, 0, 0);
  gl.clearStencil(0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  if (loadedCount === TOTAL_TEXTURES) {
    const activeAsp = getActiveAspect();
    const baseScale = Math.min(h * 0.94, w * (activeAsp > 0.65 ? 1.18 : 1.48)) * state.zoom;
    const offsetX = w * 0.5 + state.panX * baseScale;
    const offsetY = h * 0.52 + state.panY * baseScale;
    const ex = state.explode;
    lastStageLayout = { w, h, dpr, offsetX, offsetY, scale: baseScale };
    updateSpeechBubblePosition(lastStageLayout, false);

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const wireColor = isDark ? [0.78, 0.68, 0.77, 0.45] : [0.51, 0.36, 0.58, 0.42];

    if (isPurplePose()) {
      // Dedicated WebGL2 + Stencil render pipeline for #08 Deep Purple Gown poses (Head v2 eyes + blush + 5 exprs + earrings!)
      if (ex < 0.05) {
        const shCol = isDark ? [0.06, 0.02, 0.04, 0.54] : [0.24, 0.17, 0.21, 0.20];
        if (state.pose === "purple_sofa") {
          drawFloorShadow(0.02, 0.405, 0.36, 0.036, [shCol[0], shCol[1], shCol[2], shCol[3] * 0.85], w, h, offsetX, offsetY, baseScale);
        } else if (state.pose === "purple_kneel") {
          drawFloorShadow(0.02, 0.415, 0.24, 0.032, shCol, w, h, offsetX, offsetY, baseScale);
        } else if (state.pose === "purple_floor") {
          drawFloorShadow(-0.20, 0.105, 0.06, 0.014, [shCol[0], shCol[1], shCol[2], shCol[3] * 0.70], w, h, offsetX, offsetY, baseScale);
          drawFloorShadow(-0.02, 0.245, 0.22, 0.034, shCol, w, h, offsetX, offsetY, baseScale);
          drawFloorShadow(0.215, 0.252, 0.062, 0.014, [shCol[0], shCol[1], shCol[2], shCol[3] * 0.72], w, h, offsetX, offsetY, baseScale);
        }
      }

      if (state.pose === "purple_sofa") {
        const cfg = PURPLE_POSES.purple_sofa;
        const headOpts = updatePurpleSofaMeshes(ex);
        drawTexturedMesh(purpleSofaBodyMesh, textures.purpleSofaBody, 1.0, w, h, offsetX, offsetY, baseScale);
        drawTexturedMesh(purpleSofaFeetMesh, textures.purpleSofaFeet, 1.0, w, h, offsetX, offsetY, baseScale);
        const pBlush = state.blush * 0.72;
        const cL = [cfg.cheek_L_uv[0] - 0.008, cfg.cheek_L_uv[1] - 0.005];
        const cR = [cfg.cheek_R_uv[0] + 0.010, cfg.cheek_R_uv[1] - 0.006];
        drawTexturedMesh(purpleSofaHeadMesh, textures.purpleSofaHead, 1.0, w, h, offsetX, offsetY, baseScale, pBlush, 0, 0, 0, cL, cR, [0.017, 0.013]);
        drawPurpleEyesAndBlink("purple_sofa", cfg, headOpts, w, h, offsetX, offsetY, baseScale, ex);
        if (ex > 0.02 || state.mouth > 0.03) {
          const mAlpha = ex > 0.02 ? Math.max(smoothstep(0.03, 0.22, state.mouth), ex) : smoothstep(0.03, 0.22, state.mouth);
          drawTexturedMesh(purpleSofaMouthMesh, textures.purpleSofaMouth, mAlpha, w, h, offsetX, offsetY, baseScale);
        }
        if (state.showMesh) {
          drawWireframe(purpleSofaBodyMesh, wireColor, w, h, offsetX, offsetY, baseScale);
          drawWireframe(purpleSofaFeetMesh, wireColor, w, h, offsetX, offsetY, baseScale);
          drawWireframe(purpleSofaHeadMesh, wireColor, w, h, offsetX, offsetY, baseScale);
        }
      } else if (state.pose === "purple_kneel") {
        const cfg = PURPLE_POSES.purple_kneel;
        const headOpts = updatePurpleKneelMesh(ex);
        drawTexturedMesh(purpleKneelMesh, textures.purpleKneel, 1.0, w, h, offsetX, offsetY, baseScale);
        const pBlush = state.blush * 0.72;
        const cL = [cfg.cheek_L_uv[0] - 0.010, cfg.cheek_L_uv[1] - 0.006];
        const cR = [cfg.cheek_R_uv[0] + 0.012, cfg.cheek_R_uv[1] - 0.006];
        drawTexturedMesh(purpleKneelHeadMesh, textures.purpleKneelHead, 1.0, w, h, offsetX, offsetY, baseScale, pBlush, 0, 0, 0, cL, cR, [0.023, 0.013]);
        drawPurpleEyesAndBlink("purple_kneel", cfg, headOpts, w, h, offsetX, offsetY, baseScale, ex);
        if (ex > 0.02 || state.mouth > 0.03) {
          const mAlpha = ex > 0.02 ? Math.max(smoothstep(0.03, 0.22, state.mouth), ex) : smoothstep(0.03, 0.22, state.mouth);
          drawTexturedMesh(purpleKneelMouthMesh, textures.purpleKneelMouth, mAlpha, w, h, offsetX, offsetY, baseScale);
        }
        if (state.showMesh) {
          drawWireframe(purpleKneelMesh, wireColor, w, h, offsetX, offsetY, baseScale);
          drawWireframe(purpleKneelHeadMesh, wireColor, w, h, offsetX, offsetY, baseScale);
        }
      } else if (state.pose === "purple_floor") {
        const cfg = PURPLE_POSES.purple_floor;
        const headOpts = updatePurpleFloorMesh(ex);
        drawTexturedMesh(purpleFloorMesh, textures.purpleFloor, 1.0, w, h, offsetX, offsetY, baseScale);
        drawTexturedMesh(purpleFloorLegMesh, textures.purpleFloorLegFg, 1.0, w, h, offsetX, offsetY, baseScale);
        const pBlush = state.blush * 0.72;
        const cL = [cfg.cheek_L_uv[0] - 0.009, cfg.cheek_L_uv[1] - 0.006];
        const cR = [cfg.cheek_R_uv[0] + 0.010, cfg.cheek_R_uv[1] - 0.005];
        drawTexturedMesh(purpleFloorHeadMesh, textures.purpleFloorHead, 1.0, w, h, offsetX, offsetY, baseScale, pBlush, 0, 0, 0, cL, cR, [0.021, 0.012]);
        drawPurpleEyesAndBlink("purple_floor", cfg, headOpts, w, h, offsetX, offsetY, baseScale, ex);
        if (ex > 0.02 || state.mouth > 0.03) {
          const mAlpha = ex > 0.02 ? Math.max(smoothstep(0.03, 0.22, state.mouth), ex) : smoothstep(0.03, 0.22, state.mouth);
          drawTexturedMesh(purpleFloorMouthMesh, textures.purpleFloorMouth, mAlpha, w, h, offsetX, offsetY, baseScale);
        }
        drawTexturedMesh(purpleFloorHandMesh, textures.purpleFloorHandFg, 1.0, w, h, offsetX, offsetY, baseScale);
        if (state.showMesh) {
          drawWireframe(purpleFloorMesh, wireColor, w, h, offsetX, offsetY, baseScale);
          drawWireframe(purpleFloorLegMesh, wireColor, w, h, offsetX, offsetY, baseScale);
          drawWireframe(purpleFloorHeadMesh, wireColor, w, h, offsetX, offsetY, baseScale);
          drawWireframe(purpleFloorHandMesh, wireColor, w, h, offsetX, offsetY, baseScale);
        }
      }

      updateExplodeTagPositions(w, h, dpr, offsetX, offsetY, baseScale, ex);
    } else {
    // Layer 0: Subtle Ground Contact Shadows (gives unmistakable 3D lift/tap depth for stiletto heels!)
    if (ex < 0.05) {
      const shCol = isDark ? [0.06, 0.02, 0.04, 0.58] : [0.24, 0.17, 0.21, 0.24];
      if (state.pose === "sitting") {
        // Chair five-star caster base shadow + grounded supporting stiletto shadow (dangling foreground shoe floats free!)
        const chairX = (0.60 - 0.5) * ASPECT;
        const chairY = 0.845 - 0.5;
        drawFloorShadow(chairX, chairY, 0.22, 0.032, [shCol[0], shCol[1], shCol[2], shCol[3] * 0.75], w, h, offsetX, offsetY, baseScale);
        const supFootX = (0.480 - 0.5) * ASPECT;
        const supFootY = 0.955 - 0.5;
        drawFloorShadow(supFootX, supFootY, 0.056, 0.015, shCol, w, h, offsetX, offsetY, baseScale);
      } else {
        const leftFootX = (0.450 - 0.5) * ASPECT;
        const rightFootX = ((state.pose === "crossed" ? 0.668 : 0.552) - 0.5) * ASPECT;
        const leftFootY = 0.968 - 0.5;
        const rightFootY = (state.pose === "crossed" ? 0.978 : 0.968) - 0.5;
        // Left & right grounded stiletto shadows (standing shoes stay cleanly planted on floor)
        drawFloorShadow(leftFootX, leftFootY, 0.050, 0.014, shCol, w, h, offsetX, offsetY, baseScale);
        drawFloorShadow(rightFootX, rightFootY, 0.052, 0.015, shCol, w, h, offsetX, offsetY, baseScale);
      }
    }

    // Layer 1: Headless inpainted body (crossed-arms, standard, or executive sitting + foreground knee-down leg)
    if (state.pose === "sitting") {
      updateSittingBodyMesh(-0.34 * ex);
      drawTexturedMesh(sittingBodyMesh, textures.bodySitting, 1.0, w, h, offsetX, offsetY, baseScale);
      updateSittingLegMesh(-0.18 * ex);
      drawTexturedMesh(sittingLegMesh, textures.legSittingFg, 1.0, w, h, offsetX, offsetY, baseScale);
      if (state.showMesh) {
        drawWireframe(sittingBodyMesh, wireColor, w, h, offsetX, offsetY, baseScale);
        drawWireframe(sittingLegMesh, wireColor, w, h, offsetX, offsetY, baseScale);
      }
    } else {
      const activeBodyTex = state.pose === "crossed" ? textures.bodyCrossed : textures.bodyStandard;
      updateBodyMesh(-0.34 * ex);
      drawTexturedMesh(bodyMesh, activeBodyTex, 1.0, w, h, offsetX, offsetY, baseScale);
      if (state.showMesh) {
        drawWireframe(bodyMesh, wireColor, w, h, offsetX, offsetY, baseScale);
      }
    }

    // Layer 2: Clean head_base & purple hair (with dynamic rosy blush during scolding reaction!)
    const headBaseOpts = getHeadTransformOpts(-0.02 * ex, 0, false);
    updateHeadMesh(-0.02 * ex, 0);
    drawTexturedMesh(headMesh, textures.head, 1.0, w, h, offsetX, offsetY, baseScale, state.blush, state.pose === "sitting" ? 1.0 : 0.0);
    if (state.showMesh) {
      drawWireframe(headMesh, wireColor, w, h, offsetX, offsetY, baseScale);
    }

    // Layer 2.5: WebGL2 Hardware Stencil Eyes (sclera stencil -> binocular iris -> Eye Jelly gloss -> upper/lower lashes!)
    const openEyeOpacity = 1.0 - smoothstep(0.42, 0.68, state.blink);
    const eyelidClose = smoothstep(0.0, 0.62, state.blink);
    const eyeExplodeX = 0.14 * ex;
    if (openEyeOpacity > 0.01 || ex > 0.02) {
      const eyeAlpha = Math.max(openEyeOpacity, ex);
      // Restrained poised binocular gaze with asymmetric vertical limit (tight upward clamp prevents eye-roll/sanpaku!)
      const gX = state.gazeX;
      const gY = state.gazeY;
      const irisScale = 1.0 + state.pupilPulse;
      const jX = state.eyeJellyX * state.physicsScale * 0.0014;
      const jY = state.eyeJellyY * state.physicsScale * 0.0006;
      const gazeV = gY < 0 ? (gY * 0.00075) : (gY * 0.00130);

      const eyeConfigs = [
        {
          ref: 1,
          center: HEAD_V2.eyes.L.center_uv,
          scleraMesh: eyeLScleraMesh, scleraTex: textures.eyeLSclera,
          irisMesh: eyeLIrisMesh, irisTex: textures.eyeLIris,
          glossMesh: eyeLGlossMesh, glossTex: textures.eyeLGloss,
          lashMesh: eyeLLashMesh, lashTex: textures.eyeLLash,
          gazeU: gX * (gX < 0 ? 0.0044 : 0.0048),
          gazeV
        },
        {
          ref: 2,
          center: HEAD_V2.eyes.R.center_uv,
          scleraMesh: eyeRScleraMesh, scleraTex: textures.eyeRSclera,
          irisMesh: eyeRIrisMesh, irisTex: textures.eyeRIris,
          glossMesh: eyeRGlossMesh, glossTex: textures.eyeRGloss,
          lashMesh: eyeRLashMesh, lashTex: textures.eyeRLash,
          gazeU: gX * (gX > 0 ? 0.0044 : 0.0048),
          gazeV
        }
      ];

      for (const ec of eyeConfigs) {
        const closeV = ec.center[1] + 0.0020;
        // 1) Sclera writes hardware Stencil mask (ref=1/2) cleanly matching almond aperture
        updateSubHeadMesh(ec.scleraMesh, headBaseOpts, {
          extraExplodeX: eyeExplodeX, isEyePart: true,
          centerU: ec.center[0], centerV: ec.center[1],
          blinkClose: eyelidClose, closeV
        });
        gl.enable(gl.STENCIL_TEST);
        gl.stencilMask(0xff);
        gl.stencilFunc(gl.ALWAYS, ec.ref, 0xff);
        gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
        drawTexturedMesh(ec.scleraMesh, ec.scleraTex, eyeAlpha, w, h, offsetX, offsetY, baseScale, 0, 0, 0.14, 0);

        // 2) Iris + Eye Jelly Gloss strictly clipped inside Sclera Stencil!
        gl.stencilMask(0x00);
        gl.stencilFunc(gl.EQUAL, ec.ref, 0xff);
        gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);

        updateSubHeadMesh(ec.irisMesh, headBaseOpts, {
          extraExplodeX: eyeExplodeX, isEyePart: true, skipEyeExpr: true,
          centerU: ec.center[0], centerV: ec.center[1],
          shiftU: ec.gazeU, shiftV: ec.gazeV, scale: irisScale
        });
        drawTexturedMesh(ec.irisMesh, ec.irisTex, eyeAlpha, w, h, offsetX, offsetY, baseScale);

        updateSubHeadMesh(ec.glossMesh, headBaseOpts, {
          extraExplodeX: eyeExplodeX, isEyePart: true, skipEyeExpr: true,
          centerU: ec.center[0], centerV: ec.center[1],
          shiftU: ec.gazeU + jX, shiftV: ec.gazeV + jY, scale: irisScale
        });
        drawTexturedMesh(ec.glossMesh, ec.glossTex, eyeAlpha, w, h, offsetX, offsetY, baseScale);

        gl.disable(gl.STENCIL_TEST);
        gl.stencilMask(0xff);

        // 3) Crisp Upper/Lower Lashes & Crease drawn ON TOP (full stroke thickness sweeps down smoothly on blink!)
        updateSubHeadMesh(ec.lashMesh, headBaseOpts, {
          extraExplodeX: eyeExplodeX, isEyePart: true, isLash: true,
          centerU: ec.center[0], centerV: ec.center[1],
          blinkClose: eyelidClose, closeV
        });
        drawTexturedMesh(ec.lashMesh, ec.lashTex, eyeAlpha, w, h, offsetX, offsetY, baseScale);
      }
    }

    // Layer 3: Closed-eye blink patch (crossfades smoothly behind glasses once eyelid finishes closing!)
    const closedOpacity = smoothstep(0.36, 0.72, state.blink);
    if (ex > 0.02) {
      updateHeadMesh(0.28 * ex, 0);
      drawTexturedMesh(headMesh, textures.blink, Math.max(closedOpacity, ex), w, h, offsetX, offsetY, baseScale);
    } else if (closedOpacity > 0.01) {
      drawTexturedMesh(headMesh, textures.blink, closedOpacity, w, h, offsetX, offsetY, baseScale);
    }

    // Layer 3.5: Independent 3D Parallax Silver Half-Rim Glasses + Dynamic Metallic Sheen (always crisp ON TOP of eyes & blink!)
    updateSubHeadMesh(glassesMesh, headBaseOpts, { extraExplodeX: 0.36 * ex, isGlasses: true });
    const glintElapsed = now - state.glassesGlintT;
    const glintSweep = (glintElapsed >= 0 && glintElapsed < 0.75) ? Math.sin((glintElapsed / 0.75) * Math.PI * 2.0) * 1.15 : 0;
    const glintPos = (state.angleX / 30.0) * 0.85 + (state.angleY / 30.0) * 0.35 + glintSweep;
    drawTexturedMesh(glassesMesh, textures.glasses, 1.0, w, h, offsetX, offsetY, baseScale, 0, 0, 0, glintPos);
    if (state.showMesh) {
      drawWireframe(glassesMesh, wireColor, w, h, offsetX, offsetY, baseScale);
    }

    // Layer 4: Zero-ghosting anatomical speaking mouth mesh
    if (ex > 0.02) {
      updateMouthMesh(0.48 * ex, 0.07 * ex);
      drawTexturedMesh(mouthMesh, textures.mouth, Math.max(smoothstep(0.05, 0.26, state.mouth), ex), w, h, offsetX, offsetY, baseScale);
    } else if (state.mouth > 0.03) {
      const mouthAlpha = smoothstep(0.04, 0.24, state.mouth);
      updateMouthMesh(0, 0);
      drawTexturedMesh(mouthMesh, textures.mouth, mouthAlpha, w, h, offsetX, offsetY, baseScale);
    }

    updateExplodeTagPositions(w, h, dpr, offsetX, offsetY, baseScale, ex);
    } // end OL poses branch
    drawZoneOverlay(w, h, dpr, offsetX, offsetY, baseScale);
  }

  requestAnimationFrame(frame);
}

// Inspection hook for automated frame-by-frame QA (does not affect normal interaction)
window.__live2dDebug = {
  setState(patch) {
    state.followMouse = false;
    state.autoIdle = false;
    chkFollow.checked = false;
    chkAuto.checked = false;
    Object.assign(state, patch);
    if ("mouth" in patch) state.manualMouth = patch.mouth;
    if ("footTap" in patch) state.manualFoot = patch.footTap;
    if ("blink" in patch) state.manualBlink = patch.blink;
    if ("angleX" in patch) state.manualAngleX = patch.angleX;
    if ("angleY" in patch) state.manualAngleY = patch.angleY;
    if ("angleZ" in patch) state.manualAngleZ = patch.angleZ;
    if ("gazeX" in patch) { state.manualGazeX = patch.gazeX; state.gazeX = patch.gazeX; }
    if ("gazeY" in patch) { state.manualGazeY = patch.gazeY; state.gazeY = patch.gazeY; }
    if ("zoom" in patch) state.zoomTarget = patch.zoom;
    if ("panY" in patch) state.panYTarget = patch.panY;
    if ("panX" in patch) state.panXTarget = patch.panX;
    if ("scoldSquint" in patch || "surpriseWide" in patch || "smirkBrow" in patch || "coolGlance" in patch || "poutAnnoy" in patch || "blush" in patch) {
      state._debugLockExpr = true;
    }
  },
  triggerZone(zone) {
    triggerZoneReaction(zone);
  },
  setPose(pose) {
    setPose(pose);
  },
  isReady: () => loadedCount === TOTAL_TEXTURES
};

Promise.all([
  loadTexture("bodyCrossed", PART_ASSETS.bodyCrossed),
  loadTexture("bodyStandard", PART_ASSETS.bodyStandard),
  loadTexture("bodySitting", PART_ASSETS.bodySitting),
  loadTexture("legSittingFg", PART_ASSETS.legSittingFg),
  loadTexture("head", PART_ASSETS.head),
  loadTexture("eyeLSclera", PART_ASSETS.eyeLSclera),
  loadTexture("eyeRSclera", PART_ASSETS.eyeRSclera),
  loadTexture("eyeLIris", PART_ASSETS.eyeLIris),
  loadTexture("eyeRIris", PART_ASSETS.eyeRIris),
  loadTexture("eyeLGloss", PART_ASSETS.eyeLGloss),
  loadTexture("eyeRGloss", PART_ASSETS.eyeRGloss),
  loadTexture("eyeLLash", PART_ASSETS.eyeLLash),
  loadTexture("eyeRLash", PART_ASSETS.eyeRLash),
  loadTexture("glasses", PART_ASSETS.glasses),
  loadTexture("blink", PART_ASSETS.blink),
  loadTexture("mouth", PART_ASSETS.mouth),
  loadTexture("purpleSofaBody", PART_ASSETS.purpleSofaBody),
  loadTexture("purpleSofaHead", PART_ASSETS.purpleSofaHead),
  loadTexture("purpleSofaMouth", PART_ASSETS.purpleSofaMouth),
  loadTexture("purpleSofaFeet", PART_ASSETS.purpleSofaFeet),
  loadTexture("purpleKneel", PART_ASSETS.purpleKneel),
  loadTexture("purpleKneelHead", PART_ASSETS.purpleKneelHead),
  loadTexture("purpleKneelMouth", PART_ASSETS.purpleKneelMouth),
  loadTexture("purpleFloor", PART_ASSETS.purpleFloor),
  loadTexture("purpleFloorHead", PART_ASSETS.purpleFloorHead),
  loadTexture("purpleFloorMouth", PART_ASSETS.purpleFloorMouth),
  loadTexture("purpleFloorHandFg", PART_ASSETS.purpleFloorHandFg),
  loadTexture("purpleFloorLegFg", PART_ASSETS.purpleFloorLegFg),
  ...Object.entries(PURPLE_EYE_ASSETS).map(([k, uri]) => loadTexture(k, uri))
]).then(() => {
  requestAnimationFrame(frame);
});
</script>
</body>
</html>
"""


def main():
    import json
    manifest_path = PARTS_DIR / "head_v2" / "head_manifest.json"
    manifest_json = json.dumps(json.loads(manifest_path.read_text(encoding="utf-8")), ensure_ascii=False)
    purple_manifest_path = PARTS_DIR / "purple_poses_manifest.json"
    purple_manifest_obj = json.loads(purple_manifest_path.read_text(encoding="utf-8"))
    purple_manifest_json = json.dumps(purple_manifest_obj, ensure_ascii=False)
    purple_eye_assets = {}
    for pid in ("purple_sofa", "purple_kneel", "purple_floor"):
        for pk, pmeta in purple_manifest_obj[pid]["eyes_v2"]["parts"].items():
            purple_eye_assets[f"{pid}_{pk}"] = to_data_uri(pmeta["file"])
    purple_eye_assets_json = json.dumps(purple_eye_assets, ensure_ascii=False)

    html = HTML_TEMPLATE
    html = html.replace("__BODY_CROSSED_DATA_URI__", to_data_uri("body_arms_crossed.png"))
    html = html.replace("__BODY_DATA_URI__", to_data_uri("body_base.png"))
    html = html.replace("__BODY_SITTING_DATA_URI__", to_data_uri("body_sitting.png"))
    html = html.replace("__LEG_SITTING_FG_DATA_URI__", to_data_uri("leg_sitting_fg.png"))
    html = html.replace("__HEAD_BASE_DATA_URI__", to_data_uri("head_base.png"))
    html = html.replace("__EYE_L_SCLERA_DATA_URI__", to_data_uri("eye_L_sclera.png"))
    html = html.replace("__EYE_R_SCLERA_DATA_URI__", to_data_uri("eye_R_sclera.png"))
    html = html.replace("__EYE_L_IRIS_DATA_URI__", to_data_uri("eye_L_iris.png"))
    html = html.replace("__EYE_R_IRIS_DATA_URI__", to_data_uri("eye_R_iris.png"))
    html = html.replace("__EYE_L_GLOSS_DATA_URI__", to_data_uri("eye_L_gloss.png"))
    html = html.replace("__EYE_R_GLOSS_DATA_URI__", to_data_uri("eye_R_gloss.png"))
    html = html.replace("__EYE_L_LASH_DATA_URI__", to_data_uri("eye_L_lash.png"))
    html = html.replace("__EYE_R_LASH_DATA_URI__", to_data_uri("eye_R_lash.png"))
    html = html.replace("__GLASSES_DATA_URI__", to_data_uri("glasses.png"))
    html = html.replace("__BLINK_DATA_URI__", to_data_uri("eyes_closed_patch.png"))
    html = html.replace("__MOUTH_DATA_URI__", to_data_uri("mouth_open_patch.png"))
    html = html.replace("__PURPLE_SOFA_BODY_DATA_URI__", to_data_uri("purple_sofa_body.png"))
    html = html.replace("__PURPLE_SOFA_HEAD_DATA_URI__", to_data_uri("purple_sofa_head.png"))
    html = html.replace("__PURPLE_SOFA_MOUTH_DATA_URI__", to_data_uri("purple_sofa_mouth.png"))
    html = html.replace("__PURPLE_SOFA_FEET_DATA_URI__", to_data_uri("purple_sofa_feet_fg.png"))
    html = html.replace("__PURPLE_KNEEL_DATA_URI__", to_data_uri("purple_kneel.png"))
    html = html.replace("__PURPLE_KNEEL_HEAD_DATA_URI__", to_data_uri("purple_kneel_head.png"))
    html = html.replace("__PURPLE_KNEEL_MOUTH_DATA_URI__", to_data_uri("purple_kneel_mouth.png"))
    html = html.replace("__PURPLE_FLOOR_DATA_URI__", to_data_uri("purple_floor.png"))
    html = html.replace("__PURPLE_FLOOR_HEAD_DATA_URI__", to_data_uri("purple_floor_head.png"))
    html = html.replace("__PURPLE_FLOOR_MOUTH_DATA_URI__", to_data_uri("purple_floor_mouth.png"))
    html = html.replace("__PURPLE_FLOOR_HAND_FG_DATA_URI__", to_data_uri("purple_floor_hand_fg.png"))
    html = html.replace("__PURPLE_FLOOR_LEG_FG_DATA_URI__", to_data_uri("purple_floor_leg_fg.png"))
    html = html.replace("__HEAD_V2_MANIFEST_JSON__", manifest_json)
    html = html.replace("__PURPLE_POSES_MANIFEST_JSON__", purple_manifest_json)
    html = html.replace("__PURPLE_EYE_ASSETS_JSON__", purple_eye_assets_json)
    voice_manifest_path = PARTS_DIR / "voice" / "voice_manifest.json"
    voice_manifest_json = voice_manifest_path.read_text(encoding="utf-8") if voice_manifest_path.exists() else "{}"
    html = html.replace("__VOICE_MANIFEST_JSON__", voice_manifest_json)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    size_kb = OUT_HTML.stat().st_size / 1024
    print(f"Built standalone Live2D HTML demo: {OUT_HTML} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
