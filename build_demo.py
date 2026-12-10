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

  /* 说话字幕条（克制雅致，仅说话时浮现） */
  .subtitle-bar {
    position: absolute;
    left: 50%;
    bottom: 58px;
    transform: translateX(-50%) translateY(6px);
    max-width: 78%;
    padding: 9px 18px;
    border-radius: 10px;
    background: var(--bg-surface);
    border: 1px solid var(--accent);
    color: var(--text-primary);
    font-size: 14px;
    font-weight: 500;
    letter-spacing: 0.03em;
    opacity: 0;
    pointer-events: none;
    transition: opacity 200ms ease, transform 220ms ease;
    z-index: 11;
    white-space: nowrap;
  }

  .subtitle-bar.visible {
    opacity: 1;
    transform: translateX(-50%) translateY(0);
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
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    margin-top: 6px;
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

    <div class="explode-tags" id="explodeTags">
      <div class="layer-tag" id="tagBody">层 1 · 补全躯干与四肢</div>
      <div class="layer-tag" id="tagHead">层 2 · 独立头部与紫发</div>
      <div class="layer-tag" id="tagBlink">层 3 · 局部闭眼差分</div>
      <div class="layer-tag" id="tagMouth">层 4 · 局部说话口型</div>
    </div>

    <div class="subtitle-bar" id="subtitleBar"></div>
    <div class="stage-hint" id="stageHint">点头部 · 点胸口 · 点大腿根 · 点小腿 · 点高跟鞋，各有专属神态与台词 · 滚轮缩放</div>
  </main>

  <aside class="sidebar" id="sidebar">
    <section class="panel-section">
      <div class="section-title">姿态与视角</div>
      <div class="seg-group three">
        <button class="seg-btn active" id="poseCrossed" type="button">抱胸站姿</button>
        <button class="seg-btn" id="poseStandard" type="button">标准站姿</button>
        <button class="seg-btn" id="poseSitting" type="button">高管坐姿</button>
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
        <button class="seg-btn" id="btnFootTap" type="button">前后磕鞋</button>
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

      <div class="slider-item">
        <div class="slider-head"><span>高跟轻点 (Foot Tap)</span><span class="slider-val" id="valFoot">0.00</span></div>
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
        <div class="part-chip"><span>独立头与紫发</span><span>head_full.png</span></div>
        <div class="part-chip"><span>闭眼羽化贴片</span><span>eyes_closed_patch.png</span></div>
        <div class="part-chip"><span>张口羽化贴片</span><span>mouth_open_patch.png</span></div>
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
  head: "__HEAD_DATA_URI__",
  blink: "__BLINK_DATA_URI__",
  mouth: "__MOUTH_DATA_URI__"
};

const TOTAL_TEXTURES = 7;
// Measured exact sitting head & knee-joint alignment on 756x1344 canvas (0px seamless fit)
const SITTING_HEAD_SCALE = 0.945;
const SITTING_PIVOT_U = 512.0 / 756.0; // 0.6772
const SITTING_PIVOT_V = 321.0 / 1344.0; // 0.2388 (snug relaxed reclined neck length)
const SITTING_KNEE_U = 340.0 / 756.0;  // 0.4497
const SITTING_KNEE_V = 618.0 / 1344.0; // 0.4598

const IMG_W = 756;
const IMG_H = 1344;
const ASPECT = IMG_W / IMG_H; // 0.5625

// WebGL setup
const canvas = document.getElementById("glCanvas");
const stageWrap = document.getElementById("stageWrap");
const gl = canvas.getContext("webgl", { alpha: true, antialias: true, premultipliedAlpha: true });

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
  uniform float u_trimCollar;
  varying vec2 v_uv;
  void main() {
    vec4 c = texture2D(u_tex, v_uv);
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
    // Subtle rosy cheek blush tint when teasing/scolding reaction is active
    if (u_blush > 0.001) {
      vec2 lCheek = (v_uv - vec2(0.452, 0.165)) / vec2(0.026, 0.015);
      vec2 rCheek = (v_uv - vec2(0.548, 0.165)) / vec2(0.026, 0.015);
      float wL = exp(-0.5 * dot(lCheek, lCheek));
      float wR = exp(-0.5 * dot(rCheek, rCheek));
      float bw = clamp((wL + wR) * 0.42 * u_blush, 0.0, 0.45);
      // 淡绛红 (#EC7696) warm natural blush blend
      c.rgb = mix(c.rgb, vec3(0.925, 0.463, 0.588), bw);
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

// High-density Live2D ArtMeshes (extra dense for mouth lip/jaw deformation &保形 legs/heels)
const bodyMesh = buildGrid(36, 64, 0.16, 0.84, 0.16, 0.995);
const sittingBodyMesh = buildGrid(48, 72, 0.20, 0.96, 0.15, 0.98);
const sittingLegMesh = buildGrid(28, 44, 0.03, 0.53, 0.42, 0.84);
const headMesh = buildGrid(44, 52, 0.32, 0.68, 0.05, 0.26);
const mouthMesh = buildGrid(28, 22, 0.455, 0.545, 0.168, 0.193);
const shadowQuad = buildGrid(1, 1, 0, 1, 0, 1);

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
  pose: "crossed", // "crossed" | "standard" | "sitting"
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
  exprType: "none",     // "none" | "head" | "bust" | "thigh" | "calf" | "foot"
  exprStartT: -10,
  exprDur: 3.6,
  blush: 0,
  scoldSquint: 0,       // bust: sultry scolding squint
  surpriseWide: 0,      // thigh: startled wide-eye + raised brows
  smirkBrow: 0,         // calf: asymmetric teasing brow + faint smile
  coolGlance: 0,        // foot: aloof downward stiletto gaze
  poutAnnoy: 0,         // head: annoyed "don't mess my hair" furrow

  // Dedicated soft-body & limb reaction springs
  bustY: 0, bustVY: 0,
  bustX: 0, bustVX: 0,
  hipRecoil: 0, hipRecoilV: 0,
  calfSway: 0, calfSwayV: 0,
  headDodgeX: 0, headDodgeVX: 0,
  headDodgeY: 0, headDodgeVY: 0,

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
  prevAngleZ: 0
};

function gaussian(dx, dy, sx, sy) {
  return Math.exp(-0.5 * ((dx * dx) / (sx * sx) + (dy * dy) / (sy * sy)));
}

function smoothstep(edge0, edge1, x) {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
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
    const swayAngle = ax * 0.024 + az * 0.13 + ws * 0.018;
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
    x += (ws * 0.0085 + hipPulse * 0.0075) * hipBand;
    // Startled thigh/skirt-slit recoil: brief subtle inward/upward shiver across high-slit hips & upper thighs
    const thighBand = gaussian(u - 0.5, v - 0.55, 0.22, 0.11);
    x += (u - 0.5) * ASPECT * (-hipPulse * 0.042) * thighBand;
    y -= Math.abs(hipPulse) * 0.0055 * thighBand;
    y += Math.abs(ws) * 0.0025 * smoothstep(0.95, 0.50, v);

    // Subtle calf poise sway when black-stocking calves are tapped
    const calfBand = smoothstep(0.64, 0.74, v) * smoothstep(0.92, 0.84, v);
    x += calfPulse * 0.0095 * calfBand;
    y -= Math.abs(calfPulse) * 0.0030 * calfBand;

    // Subtle 3D torso perspective shift with gaze
    const upperWeight = smoothstep(0.58, 0.20, v);
    x += ax * 0.008 * upperWeight;
    y += ay * 0.004 * upperWeight;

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

    // 5. Rigid-Preserving Front-Back Stiletto Heel Tap (100% 保形不压扁、零左右甩、配地面接触投影!)
    const rightLegSide = smoothstep(0.495, 0.545, u);
    const leftLegSide = smoothstep(0.505, 0.455, u);

    if (rightLegSide > 0.001 && v > 0.62) {
      // Split cleanly into: knee forward-lift, smooth shin transition, and RIGID whole-shoe lift!
      const kneeCenterW = gaussian(u - 0.57, v - 0.715, 0.085, 0.065) * rightLegSide;
      const shinW = smoothstep(0.66, 0.88, v) * rightLegSide;
      // Whole shoe from ankle (v=0.895) to toe tip (v=0.99) moves TOGETHER as a rigid body -> ZERO squashing!
      const wholeShoeW = smoothstep(0.875, 0.910, v) * rightLegSide;
      const toeFrontW = smoothstep(0.925, 0.980, v) * rightLegSide;

      const footCenterU = state.pose === "crossed" ? 0.672 : 0.555;
      const footCenterX = (footCenterU - 0.5) * ASPECT;
      const kneeCenterX = (0.575 - 0.5) * ASPECT;

      // 1) Knee gently bends forward toward camera (subtle 3D foreshortening scale + slight lift)
      x = kneeCenterX + (x - kneeCenterX) * (1.0 + ft * 0.028 * kneeCenterW);
      y -= ft * 0.0045 * kneeCenterW;

      // 2) Whole shin & shoe lift cleanly OFF the ground shadow together (shoe height stays 98%+ intact!)
      const liftY = ft * (0.0045 * shinW + 0.0115 * wholeShoeW);
      y -= liftY;

      // 3) Subtle 3D forward perspective enlargement on lifted shoe (looks like stepping/tapping forward toward viewer!)
      const shoeScale = 1.0 + ft * 0.036 * wholeShoeW;
      x = footCenterX + (x - footCenterX) * shoeScale;
      // Tiny natural toe-pitch (only 2.5px over whole shoe so silhouette stays sleek & un-squashed!)
      y -= ft * 0.0020 * toeFrontW;

      // Keep subtle weight-shift poise without sideways flop
      x += ws * 0.003 * shinW;
    }

    // Left supporting leg (screen-left): grounded firmly, micro knee tension only
    if (leftLegSide > 0.001 && v > 0.66) {
      const leftCalfW = smoothstep(0.70, 0.88, v) * smoothstep(0.95, 0.89, v) * leftLegSide;
      x += ws * 0.003 * leftCalfW;
    }

    // 6. Neck follows head slightly at top stump so neck stays glued behind chin
    const neckW = gaussian(u - 0.5, v - 0.195, 0.055, 0.035);
    x += ax * 0.006 * neckW;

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
  const br = state.breath;
  const bx = state.bounceX * state.physicsScale;
  const by = state.bounceY * state.physicsScale;
  const hipPulse = state.hipRecoil * state.physicsScale;
  const bY = state.bustY * state.physicsScale;
  const bX = state.bustX * state.physicsScale;

  const uv = sittingBodyMesh.baseUV;
  const pos = sittingBodyMesh.posArr;

  for (let i = 0; i < sittingBodyMesh.numVerts; i++) {
    const u = uv[i * 2];
    const v = uv[i * 2 + 1];

    let x = (u - 0.5) * ASPECT;
    let y = v - 0.5;

    // 1. Seated upper torso & blouse breathing + subtle gaze lean (chair backrest outside blouse stays rock-solid!)
    const torsoMask = gaussian(u - 0.645, v - 0.330, 0.125, 0.072);
    const chestW = gaussian(u - 0.640, v - 0.332, 0.115, 0.062);
    const bustL = gaussian(u - 0.580, v - 0.330, 0.058, 0.042);
    const bustR = gaussian(u - 0.700, v - 0.330, 0.058, 0.042);
    const bustW = Math.min(1.0, (bustL + bustR) * 1.15);

    y -= br * (0.0048 * chestW + 0.0018 * torsoMask);
    x += (u - 0.640) * ASPECT * br * 0.022 * chestW;

    // Top of neck stump smoothly follows chin horizontal turn & slight tilt (anchored at collarbone v=0.258)
    // so chin NEVER detaches sideways off the neck when turning ±30 deg!
    const neckCol = smoothstep(0.052, 0.020, Math.abs(u - SITTING_PIVOT_U));
    const neckTopFollow = neckCol * smoothstep(0.260, 0.212, v) * smoothstep(0.188, 0.205, v);
    const neckW = gaussian(u - SITTING_PIVOT_U, v - SITTING_PIVOT_V, 0.048, 0.036);
    x += ax * (0.0115 * neckTopFollow + 0.0040 * neckW + 0.0038 * torsoMask);
    y += ay * (0.0048 * neckTopFollow + 0.0022 * torsoMask);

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
  } else {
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

    // 4) Zero-ghosting pure-mesh facial expressions (5 distinct moods, zero double-eyelid ghosting!)
    // Shared eye/brow anchor landmarks on 756x1344:
    // Upper lids: u=0.450/0.550, v=0.1375 | Lower lids: v=0.1475 | Inner brows: u=0.468/0.532, v=0.129 | Outer brows: u=0.440/0.560, v=0.127
    if (scoldSquint > 0.001) {
      // Bust tap: alluring narrowed gaze + slight scolding inner brow dip
      const lUpperLid = gaussian(u - 0.450, v - 0.1375, 0.024, 0.0055);
      const rUpperLid = gaussian(u - 0.550, v - 0.1375, 0.024, 0.0055);
      const lLowerLid = gaussian(u - 0.450, v - 0.1475, 0.022, 0.0045);
      const rLowerLid = gaussian(u - 0.550, v - 0.1475, 0.022, 0.0045);
      const lBrowIn = gaussian(u - 0.468, v - 0.129, 0.018, 0.005);
      const rBrowIn = gaussian(u - 0.532, v - 0.129, 0.018, 0.005);
      vv += scoldSquint * (0.0022 * (lUpperLid + rUpperLid) - 0.0011 * (lLowerLid + rLowerLid) + 0.0016 * (lBrowIn + rBrowIn));
    }

    if (surpriseWide > 0.001) {
      // Thigh tap: startled wide-open eyes + lifted brows + slight tense mouth corner tuck
      const lUpperLid = gaussian(u - 0.450, v - 0.1375, 0.023, 0.0048);
      const rUpperLid = gaussian(u - 0.550, v - 0.1375, 0.023, 0.0048);
      const lBrow = gaussian(u - 0.452, v - 0.128, 0.026, 0.0055);
      const rBrow = gaussian(u - 0.548, v - 0.128, 0.026, 0.0055);
      vv -= surpriseWide * (0.0016 * (lUpperLid + rUpperLid) + 0.0025 * (lBrow + rBrow));
    }

    if (smirkBrow > 0.001) {
      // Calf tap: playful asymmetric executive brow raise + subtle amused eye-corner lift & slight smirk
      const lBrowOut = gaussian(u - 0.442, v - 0.127, 0.024, 0.0055);
      const rBrowIn = gaussian(u - 0.538, v - 0.129, 0.022, 0.0050);
      const lLower = gaussian(u - 0.448, v - 0.1475, 0.021, 0.0042);
      const rLower = gaussian(u - 0.552, v - 0.1475, 0.021, 0.0042);
      const lCorner = gaussian(u - 0.482, v - 0.1785, 0.013, 0.0045);
      const rCorner = gaussian(u - 0.518, v - 0.1785, 0.013, 0.0045);
      vv += smirkBrow * (-0.0026 * lBrowOut + 0.0012 * rBrowIn - 0.0009 * (lLower + rLower) - 0.0013 * (lCorner + rCorner * 0.65));
    }

    if (coolGlance > 0.001) {
      // Foot/stiletto tap: aloof half-lidded superior downward gaze (no blush, composed authority)
      const lUpperLid = gaussian(u - 0.450, v - 0.1375, 0.024, 0.0052);
      const rUpperLid = gaussian(u - 0.550, v - 0.1375, 0.024, 0.0052);
      const lBrow = gaussian(u - 0.458, v - 0.129, 0.024, 0.0050);
      const rBrow = gaussian(u - 0.542, v - 0.129, 0.024, 0.0050);
      vv += coolGlance * (0.0019 * (lUpperLid + rUpperLid) + 0.0012 * (lBrow + rBrow));
    }

    if (poutAnnoy > 0.001) {
      // Head/hair tap: slightly annoyed furrowed inner brows + raised outer brow ("don't ruin my hair")
      const lBrowIn = gaussian(u - 0.468, v - 0.129, 0.017, 0.0050);
      const rBrowIn = gaussian(u - 0.532, v - 0.129, 0.017, 0.0050);
      const lBrowOut = gaussian(u - 0.436, v - 0.127, 0.018, 0.0050);
      const rBrowOut = gaussian(u - 0.564, v - 0.127, 0.018, 0.0050);
      const lLower = gaussian(u - 0.450, v - 0.1475, 0.020, 0.0042);
      const rLower = gaussian(u - 0.550, v - 0.1475, 0.020, 0.0042);
      vv += poutAnnoy * (0.0020 * (lBrowIn + rBrowIn) - 0.0012 * (lBrowOut + rBrowOut) - 0.0008 * (lLower + rLower));
    }
  }

  let x = (uu - 0.5) * ASPECT;
  let y = vv - 0.5;

  // 1. Volume-preserving 3D spherical head parallax (zero paper-thin hair squashing!)
  // Wide smooth facial falloff keeps cheek-to-hair transition silky (local width stays >= 84% at max turn!)
  const faceCoreW = gaussian(u - faceU, v - faceV, 0.068, 0.050);
  const headMassW = gaussian(u - faceU, v - 0.142, 0.155, 0.100);

  // Smooth monotonic horizontal shift: face leads subtly, outer hair follows gently in same direction (never collides backward!)
  x += ax * (0.0092 * faceCoreW + 0.0036 * headMassW);
  // On sitting pose, damp upward chin/head lift when looking UP (ay < 0) so neck never looks overly stretched!
  const ayJawDamp = (opts.isSitting && ay < 0) ? (1.0 - smoothstep(0.155, 0.195, v) * 0.55) : 1.0;
  const ayHead = (opts.isSitting && ay < 0) ? ay * 0.72 : ay;
  y += ayHead * (0.0105 * faceCoreW * ayJawDamp + 0.0020 * headMassW * ayJawDamp);

  // Subtle 3D cylindrical foreshortening: near-side hair stays full/fluffy (+4%), far-side gently curves (-5% max)
  const relU = u - faceU;
  const farSideFactor = Math.max(0, relU * ax) / 0.12;   // >0 on side head turns toward
  const nearSideFactor = Math.max(0, -relU * ax) / 0.12; // >0 on side exposed to viewer
  const depthScaleX = 1.0 - Math.min(0.050, farSideFactor * 0.045) + Math.min(0.042, nearSideFactor * 0.036);
  x *= depthScaleX;

  // Gentle 3D pitch curvature on crown & cheek sides when turning diagonally
  y += relU * ASPECT * ax * ay * 0.032;

  // 2. Bilateral length-preserving arc-pendulum hair physics (independent left/right curls + 2-stage S-wave!)
  if (!isMouthPatch) {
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
  const pivotY = 0.202 - 0.5;
  const bodySwayX = isSitting
    ? ax * 0.0045
    : Math.sin(ax * 0.024 + az * 0.13 + ws * 0.018) * (0.45 - pivotY) + ax * 0.008;
  const bodyBreathY = isSitting
    ? -br * 0.0022
    : -br * 0.0032 + Math.abs(ws) * 0.0022;
  // Slightly tighter head-tilt rotation on sitting pose keeps chin snugly seated over neck!
  const rot = isSitting ? (az * 0.50 + ax * 0.055) : (az * 0.62 + ax * 0.075);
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
    poutAnnoy: state.poutAnnoy
  };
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

function drawTexturedMesh(mesh, texture, opacity, w, h, offsetX, offsetY, scale, blushAmt = 0, trimCollar = 0) {
  if (!texture || opacity <= 0.001) return;
  gl.useProgram(texProg);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_resolution"), w, h);
  gl.uniform2f(gl.getUniformLocation(texProg, "u_offset"), offsetX, offsetY);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_scale"), scale);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_opacity"), opacity);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_blush"), blushAmt);
  gl.uniform1f(gl.getUniformLocation(texProg, "u_trimCollar"), trimCollar);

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
const subtitleBar = document.getElementById("subtitleBar");
const txtSay = document.getElementById("txtSay");
const explodeTags = document.getElementById("explodeTags");

// Text-driven Lip-Sync & Web Speech TTS engine (calm executive cadence!)
const NORMAL_LINES = [
  "报告放桌上，没事就可以出去了。",
  "这点小事，还需要我亲自再教一遍吗？",
  "看够了吗？今天的方案可还没交。"
];
const HEAD_LINES = [
  "喂，别随便乱摸上司的头发，发型弄乱了你赔吗？",
  "摸头？你小子……是把我当小姑娘哄呢？",
  "手拿开，再碰就把这周的报表全交给你写。"
];
const SCOLD_LINES = [
  "喂……你的眼睛，在往哪儿看呢？",
  "手别乱碰……胆子倒是不小啊。",
  "嗯？再乱点的话，今晚留下来加班。"
];
const THIGH_LINES = [
  "嘶……你手往哪儿放呢？开叉这儿也是你能碰的？",
  "胆子越来越肥了啊……手再往上挪一寸试试？",
  "嗯？工作时间动手动脚，是不想在公司混了吗？"
];
const CALF_LINES = [
  "怎么，黑丝有这么好看？眼睛都快贴上去了。",
  "盯着我腿看半天了，方案想出几个字啦？",
  "呵……挺诚实嘛，不过光看不干活可不行。"
];
const FOOT_LINES = [
  "蹲那么低干嘛？想替我擦这双红底高跟鞋吗？",
  "别碰鞋跟，踩到你手我可不负责。",
  "怎么，连我的高跟鞋都不放过？真是拿你没办法。"
];
const lineCursor = { normal: 0, head: 0, bust: 0, thigh: 0, calf: 0, foot: 0 };

function nextLine(bucket, list) {
  const line = list[lineCursor[bucket] % list.length];
  lineCursor[bucket]++;
  return line;
}

function buildTimelineForText(text) {
  const tl = [];
  let cursor = 0.10;
  // Unhurried, realistic executive speaking tempo (~0.32s per character, crisp pauses on punctuation)
  const wideChars = /[啊呀哈吧呢嘛啦哒吗哪看大加班方案报告再]/;
  const roundChars = /[哦喔嗯哼我桌出走手碰够乱不都]/;
  const closedChars = /[闭不别没满么嘛]/;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (/[，,、；;]/.test(ch)) {
      cursor += 0.42;
    } else if (/[。！？!?.…\s]/.test(ch)) {
      cursor += 0.26;
    } else {
      const dur = 0.28 + ((i * 5) % 3) * 0.04;
      const open = wideChars.test(ch) ? 0.92 : roundChars.test(ch) ? 0.68 : (0.58 + ((i * 11) % 3) * 0.12);
      const form = wideChars.test(ch) ? 0.65 : roundChars.test(ch) ? -0.65 : (((i % 3) - 1) * 0.35);
      // Add brief pre-closure on bilabial consonants (b/p/m) so lips visibly close between syllables!
      if (closedChars.test(ch)) cursor += 0.05;
      tl.push({ charIndex: i, start: cursor, end: cursor + dur, open, form });
      cursor += dur + 0.05;
    }
  }
  return { tl, totalDur: cursor + 0.25 };
}

function speakLine(text) {
  const clean = (text || "").trim();
  if (!clean) return;
  const { tl, totalDur } = buildTimelineForText(clean);
  state.manualMouth = null; // Each new line takes back automatic lip-sync.
  state.speechTimeline = tl;
  state.speechStartT = performance.now() * 0.001;
  state.speechTotalDur = totalDur;
  state.speechText = clean;
  subtitleBar.textContent = clean;
  subtitleBar.classList.add("visible");

  // Browser TTS voice synced cleanly to lip timeline via onstart / onboundary / onend!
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

function triggerZoneReaction(zone) {
  const nowS = performance.now() * 0.001;
  state._debugLockExpr = false;
  state.exprType = zone;
  state.exprStartT = nowS;

  if (zone === "bust") {
    state.exprDur = 3.8;
    state.bustVY += 4.6;
    state.bustVX += (Math.random() > 0.5 ? 1 : -1) * 2.1;
    state.hairVX += (Math.random() > 0.5 ? 1 : -1) * 1.4;
    speakLine(nextLine("bust", SCOLD_LINES));
  } else if (zone === "head") {
    state.exprDur = 3.4;
    state.blinkAnimT = 0;
    const side = Math.random() > 0.5 ? 1 : -1;
    state.headDodgeVX += side * 22.0;
    state.headDodgeVY -= 10.0;
    state.hairVX += side * 2.4;
    state.hairTipVX += side * 1.8;
    speakLine(nextLine("head", HEAD_LINES));
  } else if (zone === "thigh") {
    state.exprDur = 3.7;
    state.blinkAnimT = 0;
    const side = Math.random() > 0.5 ? 1 : -1;
    state.hipRecoilV += side * 7.2;
    state.bustVY += 2.4;
    state.headDodgeVY -= 12.0;
    state.hairVX += side * 1.6;
    speakLine(nextLine("thigh", THIGH_LINES));
  } else if (zone === "calf") {
    state.exprDur = 3.6;
    state.blinkAnimT = 0;
    const side = Math.random() > 0.5 ? 1 : -1;
    state.calfSwayV += side * 5.8;
    state.hairVX += side * 1.1;
    speakLine(nextLine("calf", CALF_LINES));
  } else if (zone === "foot") {
    state.exprDur = 3.5;
    state.footTapAnimT = 0;
    state.footTapDouble = true;
    state.glanceDownUntil = nowS + 2.2;
    state.blinkAnimT = 0;
    speakLine(nextLine("foot", FOOT_LINES));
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
  if (!state.voiceEnabled && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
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

function setPose(pose) {
  state.pose = pose;
  poseCrossed.classList.toggle("active", pose === "crossed");
  poseStandard.classList.toggle("active", pose === "standard");
  poseSitting.classList.toggle("active", pose === "sitting");
  if (viewPortrait.classList.contains("active")) {
    setView("portrait");
  }
}

poseCrossed.addEventListener("click", () => setPose("crossed"));
poseStandard.addEventListener("click", () => setPose("standard"));
poseSitting.addEventListener("click", () => setPose("sitting"));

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
  state.footTapAnimT = 0;
  state.footTapDouble = true;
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
  state.speechStartT = -10;
  state.exprType = "none";
  state.exprStartT = -10;
  state.footTapAnimT = -1;
  subtitleBar.classList.remove("visible");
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
    const baseScale = Math.min(h * 0.94, w * 1.48) * state.zoom;
    const offsetX = w * 0.5 + state.panX * baseScale;
    const offsetY = h * 0.52 + state.panY * baseScale;

    const clickPxX = (e.clientX - rect.left) * dpr;
    const clickPxY = (e.clientY - rect.top) * dpr;
    const normX = (clickPxX - offsetX) / baseScale;
    const normY = (clickPxY - offsetY) / baseScale;
    const hitU = normX / ASPECT + 0.5;
    const hitV = normY + 0.5;
    const nowS = performance.now() * 0.001;

    if (state.pose === "sitting") {
      // Sitting pose UV zones (measured on 756x1344 body_sitting.png + head_full.png):
      if (hitV >= 0.085 && hitV < 0.255 && hitU >= 0.53 && hitU <= 0.80) {
        triggerZoneReaction("head");
      } else if (hitV >= 0.255 && hitV <= 0.405 && hitU >= 0.46 && hitU <= 0.83) {
        triggerZoneReaction("bust");
      } else if (
        (hitV >= 0.680 && hitV <= 0.845 && hitU >= 0.04 && hitU <= 0.34) ||
        (hitV >= 0.855 && hitV <= 0.975 && hitU >= 0.40 && hitU <= 0.56)
      ) {
        // Giant foreground dangling red-sole stiletto OR lower supporting stiletto
        triggerZoneReaction("foot");
      } else if (
        (hitV >= 0.545 && hitV <= 0.745 && hitU >= 0.16 && hitU <= 0.43) ||
        (hitV >= 0.585 && hitV <= 0.855 && hitU >= 0.41 && hitU <= 0.57)
      ) {
        // Dangling crossed black-stocking calf OR supporting vertical calf
        triggerZoneReaction("calf");
      } else if (hitV >= 0.405 && hitV <= 0.605 && hitU >= 0.34 && hitU <= 0.79) {
        // Crossed upper thigh & high-slit purple-grey pencil skirt
        triggerZoneReaction("thigh");
      }
    } else {
      if (hitV >= 0.05 && hitV < 0.225 && hitU >= 0.32 && hitU <= 0.68) {
        // Clicked head / purple hair -> annoyed "don't mess my hair" dodge + hair wave + line
        triggerZoneReaction("head");
      } else if (hitV >= 0.225 && hitV <= 0.405 && hitU >= 0.30 && hitU <= 0.70) {
        // Clicked bust area -> soft bust bounce + scolding alluring gaze + blush + teasing line
        triggerZoneReaction("bust");
      } else if (hitV > 0.405 && hitV <= 0.675 && hitU >= 0.28 && hitU <= 0.72) {
        // Clicked upper thigh / high-slit skirt -> startled wide eyes + strong blush + hip recoil + line
        triggerZoneReaction("thigh");
      } else if (hitV > 0.675 && hitV <= 0.880 && hitU >= 0.32 && hitU <= 0.72) {
        // Clicked black-stocking calves -> playful asymmetric brow raise + faint smile + calf sway + line
        triggerZoneReaction("calf");
      } else if (hitV > 0.880 && hitV <= 0.998 && hitU >= 0.34 && hitU <= 0.76) {
        // Clicked red-sole stiletto heels -> aloof superior gaze + crisp front-back double heel tap + line
        triggerZoneReaction("foot");
      }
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
      : state.exprType === "thigh" ? exprEnv * 0.88
      : state.exprType === "head" ? exprEnv * 0.32
      : state.exprType === "calf" ? exprEnv * 0.24
      : 0;
    const tScold = state.exprType === "bust" ? exprEnv : 0;
    const tSurprise = state.exprType === "thigh" ? exprEnv : 0;
    const tSmirk = state.exprType === "calf" ? exprEnv : 0;
    const tCool = state.exprType === "foot" ? exprEnv : 0;
    const tPout = state.exprType === "head" ? exprEnv : 0;
    const eLerp = 1 - Math.exp(-10.5 * dt);
    state.blush += (tBlush - state.blush) * (1 - Math.exp(-8 * dt));
    state.scoldSquint += (tScold - state.scoldSquint) * eLerp;
    state.surpriseWide += (tSurprise - state.surpriseWide) * eLerp;
    state.smirkBrow += (tSmirk - state.smirkBrow) * eLerp;
    state.coolGlance += (tCool - state.coolGlance) * eLerp;
    state.poutAnnoy += (tPout - state.poutAnnoy) * eLerp;
  }

  let tAX = state.manualAngleX;
  let tAY = state.manualAngleY;
  let tAZ = state.manualAngleZ;

  if (state.followMouse && !prefersReduced) {
    tAX = state.mouseX * 24.0 + Math.sin(now * 0.55) * 1.8;
    tAY = state.mouseY * 18.0 + Math.cos(now * 0.42) * 1.2;
    tAZ = state.mouseX * -7.5 + Math.sin(now * 0.48) * 1.1;
  }

  if (isSpeaking && !prefersReduced) {
    tAY += Math.sin(speakElapsed * 2.6) * 2.1;
    tAZ += Math.sin(speakElapsed * 1.5 + 0.5) * 1.8;
  }
  if (exprEnv > 0.01 && !prefersReduced) {
    if (state.exprType === "bust") {
      // Alluring scolding pose: graceful head tilt + peer over oval glasses rims
      tAZ += exprEnv * 8.5;
      tAY += exprEnv * 6.5;
      tAX += exprEnv * -5.0;
    } else if (state.exprType === "head") {
      // Annoyed dodge + proud chin lift ("don't mess my hair")
      tAX += exprEnv * -7.0;
      tAY += exprEnv * -5.5;
      tAZ += exprEnv * -6.5;
    } else if (state.exprType === "thigh") {
      // Startled rigid gaze downward at intruder's hand
      tAX += exprEnv * 5.0;
      tAY += exprEnv * 11.5;
      tAZ += exprEnv * -5.5;
    } else if (state.exprType === "calf") {
      // Playful teasing tilt + sizing you up with amusement
      tAX += exprEnv * -6.5;
      tAY += exprEnv * 7.5;
      tAZ += exprEnv * 9.5;
    } else if (state.exprType === "foot") {
      // Superior aloof chin-up side-glance while tapping red-sole stiletto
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

  // Gentle organic stance weight shift across hips & legs
  const targetWS = (!prefersReduced)
    ? (state.followMouse ? state.mouseX * 0.45 : 0) + (state.autoIdle ? Math.sin(now * 0.65) * 0.35 : 0)
    : 0;
  state.weightShift += (targetWS - state.weightShift) * (1 - Math.exp(-3.2 * dt));

  // Breath cycle (~3.8s gentle rhythm)
  state.breath = (state.autoIdle && !prefersReduced)
    ? 0.5 + 0.5 * Math.sin(now * 1.65)
    : 0.5;

  // Natural blinking (NO translucent partial blink during scold — scolding uses crisp mesh squint instead!)
  let blinkVal = state.manualBlink;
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
    mouthTarget = mMax;
  }
  state.mouth += (mouthTarget - state.mouth) * (1 - Math.exp(-13 * dt));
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

  const kDodge = 85.0, dDodge = 9.5;
  state.headDodgeVX += (-state.headDodgeX * kDodge - state.headDodgeVX * dDodge) * dt;
  state.headDodgeVY += (-state.headDodgeY * kDodge - state.headDodgeVY * dDodge) * dt;
  state.headDodgeX += state.headDodgeVX * dt;
  state.headDodgeY += state.headDodgeVY * dt;

  // Front-to-Back Heel Tap timing (crisp toe lift -> decisive tap down!)
  let footTarget = state.manualFoot;
  if (state.autoIdle && !prefersReduced) {
    if (now >= state.nextFootTapAt && state.footTapAnimT < 0) {
      state.footTapAnimT = 0;
      state.footTapDouble = Math.random() < 0.5;
      state.nextFootTapAt = now + 4.8 + Math.random() * 4.0;
    }
  }
  if (state.footTapAnimT >= 0) {
    state.footTapAnimT += dt;
    const tapPeriod = 0.58;
    const totalDur = state.footTapDouble ? tapPeriod * 2 : tapPeriod;
    if (state.footTapAnimT >= totalDur) {
      state.footTapAnimT = -1;
    } else {
      const p = (state.footTapAnimT % tapPeriod) / tapPeriod;
      // Smooth toe lift, crisp downward tap impact onto floor
      const lift = p < 0.58 ? smoothstep(0, 0.58, p) : 1.0 - smoothstep(0.58, 0.88, p);
      footTarget = Math.max(footTarget, lift * 0.95);
    }
  }
  state.footTap += (footTarget - state.footTap) * (1 - Math.exp(-18 * dt));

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

  // Render
  gl.clearColor(0, 0, 0, 0);
  gl.clear(gl.COLOR_BUFFER_BIT);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  if (loadedCount === TOTAL_TEXTURES) {
    const baseScale = Math.min(h * 0.94, w * 1.48) * state.zoom;
    const offsetX = w * 0.5 + state.panX * baseScale;
    const offsetY = h * 0.52 + state.panY * baseScale;
    const ex = state.explode;

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const wireColor = isDark ? [0.78, 0.68, 0.77, 0.45] : [0.51, 0.36, 0.58, 0.42];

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
        // Left grounded shadow
        drawFloorShadow(leftFootX, leftFootY, 0.050, 0.014, shCol, w, h, offsetX, offsetY, baseScale);
        // Right tapping shoe shadow softens & expands slightly as heel lifts off floor!
        const ft = state.footTap;
        const rCol = [shCol[0], shCol[1], shCol[2], shCol[3] * (1.0 - ft * 0.45)];
        drawFloorShadow(rightFootX + ft * 0.004, rightFootY + ft * 0.003, 0.052 * (1.0 + ft * 0.28), 0.015 * (1.0 + ft * 0.30), rCol, w, h, offsetX, offsetY, baseScale);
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

    // Layer 2: Isolated head & purple hair (with dynamic rosy blush during scolding reaction!)
    updateHeadMesh(-0.02 * ex, 0);
    drawTexturedMesh(headMesh, textures.head, 1.0, w, h, offsetX, offsetY, baseScale, state.blush, state.pose === "sitting" ? 1.0 : 0.0);
    if (state.showMesh) {
      drawWireframe(headMesh, wireColor, w, h, offsetX, offsetY, baseScale);
    }

    // Layer 3: Blink patch (in exploded mode show it separated so user sees the isolated patch!)
    if (ex > 0.02) {
      updateHeadMesh(0.26 * ex, 0);
      drawTexturedMesh(headMesh, textures.blink, Math.max(state.blink, ex), w, h, offsetX, offsetY, baseScale);
    } else if (state.blink > 0.01) {
      drawTexturedMesh(headMesh, textures.blink, state.blink, w, h, offsetX, offsetY, baseScale);
    }

    // Layer 4: Zero-ghosting anatomical speaking mouth mesh
    if (ex > 0.02) {
      updateMouthMesh(0.46 * ex, 0.07 * ex);
      drawTexturedMesh(mouthMesh, textures.mouth, Math.max(smoothstep(0.05, 0.26, state.mouth), ex), w, h, offsetX, offsetY, baseScale);
    } else if (state.mouth > 0.03) {
      // Smooth blend in [0.04..0.24], then 100% opaque anatomical jaw+lip unfolding (zero ghosting, zero chin line!)
      const mouthAlpha = smoothstep(0.04, 0.24, state.mouth);
      updateMouthMesh(0, 0);
      drawTexturedMesh(mouthMesh, textures.mouth, mouthAlpha, w, h, offsetX, offsetY, baseScale);
    }

    updateExplodeTagPositions(w, h, dpr, offsetX, offsetY, baseScale, ex);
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
  loadTexture("blink", PART_ASSETS.blink),
  loadTexture("mouth", PART_ASSETS.mouth)
]).then(() => {
  requestAnimationFrame(frame);
});
</script>
</body>
</html>
"""


def main():
    html = HTML_TEMPLATE
    html = html.replace("__BODY_CROSSED_DATA_URI__", to_data_uri("body_arms_crossed.png"))
    html = html.replace("__BODY_DATA_URI__", to_data_uri("body_base.png"))
    html = html.replace("__BODY_SITTING_DATA_URI__", to_data_uri("body_sitting.png"))
    html = html.replace("__LEG_SITTING_FG_DATA_URI__", to_data_uri("leg_sitting_fg.png"))
    html = html.replace("__HEAD_DATA_URI__", to_data_uri("head_full.png"))
    html = html.replace("__BLINK_DATA_URI__", to_data_uri("eyes_closed_patch.png"))
    html = html.replace("__MOUTH_DATA_URI__", to_data_uri("mouth_open_patch.png"))
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    size_kb = OUT_HTML.stat().st_size / 1024
    print(f"Built standalone Live2D HTML demo: {OUT_HTML} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
