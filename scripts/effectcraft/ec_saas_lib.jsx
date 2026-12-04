// ec_saas_lib.jsx — Thu vien ExtendScript ES3 chuyen nghiep cho EffectCraft 0.17.0 (v4.0 Cinema Motion Engine)
// Skill: effectcraft-saas-motion (SaaS UI Demo, Kinetic Typography VN, Explainer/Data Viz, Logo Reveal)
// Quy uoc: 100% ES3 (chi dung var, function, for; khong let/const/arrow/template/Array.map/JSON).
// Toa do mac dinh: 1920x1080, 30 fps (hoac 60 fps voi preset 1080p60/4k60/vertical60), goc tren-trai.

var SAAS = {};
(function (S) {
  // =========================================================================
  // 1. CONFIG & THEMES
  // =========================================================================
  S.VERSION = '4.0.0';

  S.PRESETS = {
    '1080p': { W: 1920, H: 1080, FPS: 30, scale: 1 },
    '4k': { W: 3840, H: 2160, FPS: 30, scale: 2 },
    'vertical': { W: 1080, H: 1920, FPS: 30, scale: 1 },
    '1080p60': { W: 1920, H: 1080, FPS: 60, scale: 1 },
    '4k60': { W: 3840, H: 2160, FPS: 60, scale: 2 },
    'vertical60': { W: 1080, H: 1920, FPS: 60, scale: 1 }
  };

  S.PRESET_NAME = '1080p';
  S.QUALITY = (typeof __SAAS_QUALITY__ !== 'undefined' && __SAAS_QUALITY__)
    ? String(__SAAS_QUALITY__).toLowerCase()
    : 'studio';
  S.SCALE = 1;
  S.s = function (v) { return Math.round(v * S.SCALE); };

  S.W = 1920;
  S.H = 1080;
  S.FPS = 30;
  S.CONTROL = null;
  S._audioCache = {};
  S._mediaCache = {};

  S.COLOR_KEYS = [
    'bg', 'surface', 'surface2', 'border',
    'primary', 'accent', 'text', 'muted', 'success', 'danger'
  ];

  S.THEMES = {
    dark_saas: {
      bg: [11, 15, 25],
      surface: [18, 24, 38],
      surface2: [28, 37, 56],
      border: [45, 58, 86],
      primary: [59, 130, 246],
      accent: [129, 140, 248],
      text: [248, 250, 252],
      muted: [148, 163, 184],
      success: [16, 185, 129],
      danger: [239, 68, 68]
    },
    light_saas: {
      bg: [248, 250, 252],
      surface: [255, 255, 255],
      surface2: [241, 245, 249],
      border: [226, 232, 240],
      primary: [37, 99, 235],
      accent: [99, 102, 241],
      text: [15, 23, 42],
      muted: [100, 116, 139],
      success: [5, 150, 105],
      danger: [220, 38, 38]
    },
    bento_cobalt: {
      bg: [9, 14, 34],
      surface: [16, 26, 58],
      surface2: [24, 40, 88],
      border: [48, 76, 148],
      primary: [0, 104, 255],
      accent: [56, 189, 248],
      text: [255, 255, 255],
      muted: [165, 186, 224],
      success: [34, 197, 94],
      danger: [244, 63, 94]
    },
    editorial_warm: {
      bg: [250, 247, 242],
      surface: [255, 253, 249],
      surface2: [243, 237, 228],
      border: [224, 214, 198],
      primary: [217, 119, 6],
      accent: [234, 88, 12],
      text: [28, 25, 23],
      muted: [120, 113, 108],
      success: [22, 163, 74],
      danger: [220, 38, 38]
    },
    opa_brand: {
      bg: [10, 15, 29],
      surface: [16, 25, 45],
      surface2: [23, 36, 64],
      border: [40, 63, 112],
      primary: [0, 104, 255],
      accent: [77, 148, 255],
      text: [255, 255, 255],
      muted: [148, 163, 184],
      success: [34, 197, 94],
      danger: [220, 38, 38]
    }
  };

  S.THEME_NAME = 'dark_saas';
  S.THEME = S.THEMES.dark_saas;

  S.FONT = {
    head: 'BeVietnamPro-ExtraBold',
    bold: 'BeVietnamPro-Bold',
    semi: 'BeVietnamPro-SemiBold',
    body: 'BeVietnamPro-Medium',
    regular: 'BeVietnamPro-Regular'
  };

  S.report = {
    comps: [],
    layers: 0,
    texts: [],
    warnings: [],
    errors: [],
    placements: [],
    scenes: [],
    wasmEffects: [],
    gates: {}
  };

  S.init = function (opts) {
    opts = opts || {};
    var preKey = '1080p';
    var pre = S.PRESETS['1080p'];
    var unknownPreset = null;
    if (opts.preset !== undefined && opts.preset !== null) {
      var reqKey = String(opts.preset).toLowerCase();
      if (S.PRESETS[reqKey]) {
        preKey = reqKey;
        pre = S.PRESETS[reqKey];
      } else {
        unknownPreset = opts.preset;
      }
    }
    S.PRESET_NAME = preKey;
    if (opts.quality !== undefined && opts.quality !== null && String(opts.quality) !== '') {
      S.QUALITY = String(opts.quality).toLowerCase();
    } else if (typeof __SAAS_QUALITY__ !== 'undefined' && __SAAS_QUALITY__) {
      S.QUALITY = String(__SAAS_QUALITY__).toLowerCase();
    } else {
      S.QUALITY = 'studio';
    }
    S.SCALE = (opts.scale !== undefined) ? opts.scale : pre.scale;
    S.W = opts.W || opts.w || pre.W;
    S.H = opts.H || opts.h || pre.H;
    S.FPS = opts.FPS || opts.fps || pre.FPS;
    if (typeof opts.theme === 'string' && S.THEMES[opts.theme]) {
      S.THEME_NAME = opts.theme;
      S.THEME = S.THEMES[opts.theme];
    } else if (opts.theme && typeof opts.theme === 'object') {
      S.THEME_NAME = 'custom';
      S.THEME = opts.theme;
    } else {
      S.THEME_NAME = 'dark_saas';
      S.THEME = S.THEMES.dark_saas;
    }
    S.CONTROL = null;
    S._audioCache = {};
    S._mediaCache = {};
    S.report = {
      comps: [],
      layers: 0,
      texts: [],
      warnings: [],
      errors: [],
      placements: [],
      scenes: [],
      wasmEffects: [],
      gates: {}
    };
    if (unknownPreset !== null) {
      S.report.warnings.push('Preset khong ton tai: "' + unknownPreset + '", dung mac dinh 1080p');
    }
    return S;
  };

  // Dang ky moc canh vao S.report.scenes de --qa-per-scene tu chup QA theo tung canh
  S.registerScene = function (id, startSec, durSec, label) {
    var st = (startSec !== undefined && startSec !== null) ? Number(startSec) : 0;
    var dur = (durSec !== undefined && durSec !== null) ? Number(durSec) : 0;
    var entry = {
      id: String(id || ('scene_' + (S.report.scenes.length + 1))),
      start: st,
      duration: dur,
      end: st + dur,
      label: (label !== undefined && label !== null) ? String(label) : String(id || '')
    };
    S.report.scenes.push(entry);
    return entry;
  };

  // Bat Motion Blur cap Composition (tu bo qua sach o che do 'draft')
  S.enableMotionBlur = function (comp, opts) {
    opts = opts || {};
    if (!comp || S.QUALITY === 'draft') return false;
    try { comp.motionBlur = true; } catch (eMb) { }
    try { comp.shutterAngle = (opts.shutterAngle !== undefined) ? opts.shutterAngle : 180; } catch (eSa) { }
    try { comp.shutterPhase = (opts.shutterPhase !== undefined) ? opts.shutterPhase : -90; } catch (eSp) { }
    try {
      comp.motionBlurSamplesPerFrame = (opts.samplesPerFrame !== undefined)
        ? opts.samplesPerFrame
        : ((S.QUALITY === 'master' || S.QUALITY === 'high') ? 32 : 16);
    } catch (eSm) { }
    try {
      comp.motionBlurAdaptiveSampleLimit = (opts.adaptiveSampleLimit !== undefined)
        ? opts.adaptiveSampleLimit
        : 64;
    } catch (eAl) { }
    return true;
  };

  function isThemeKey(key) {
    if (typeof key !== 'string') return false;
    return S.THEME[key] !== undefined;
  }

  S.rgb = function (colorOrKey) {
    var c;
    if (colorOrKey instanceof Array) {
      if (colorOrKey[0] > 1 || colorOrKey[1] > 1 || colorOrKey[2] > 1) {
        return [colorOrKey[0] / 255, colorOrKey[1] / 255, colorOrKey[2] / 255];
      }
      return [colorOrKey[0], colorOrKey[1], colorOrKey[2]];
    }
    c = S.THEME[colorOrKey];
    if (!c) {
      S.report.warnings.push('Mau khong ton tai trong theme "' + S.THEME_NAME + '": ' + colorOrKey);
      c = S.THEME.primary;
    }
    return [c[0] / 255, c[1] / 255, c[2] / 255];
  };

  // =========================================================================
  // 2. TIMING & EASING
  // =========================================================================
  S.t = function (frames) { return frames / S.FPS; };
  S.f = function (sec) { return Math.round(sec * S.FPS); };

  // Moi preset: o = [he so toc do, influence %] cho key dau, i = cho key sau.
  S.EASE = {
    BRAND: { o: [4, 20], i: [0, 80] },           // cubic-bezier(0.2, 0.8, 0.2, 1)
    EXIT: { o: [0, 60], i: [4, 20] },            // cubic-bezier(0.6, 0, 0.8, 0.2)
    MASK: { o: [0, 15.2], i: [0, 100] },         // vao nhanh, duoi dai muot
    OVERSHOOT: { o: [2.8, 30], i: [0, 72] },     // bat nhe nang luong
    SOFT: { o: [0, 50], i: [0, 50] },            // ease-in-out em
    PUSH: { o: [0, 85], i: [2.2, 30] },          // tang toc toi diem cat
    SNAP: { o: [5, 15], i: [0, 88] },            // micro-interaction UI
    // v4.0 Studio Speed-Graph Curves
    EXPO_OUT: { o: [5.2, 19], i: [0, 84] },
    QUINT_OUT: { o: [4.35, 23], i: [0, 76] },
    SILK_IO: { o: [0, 78], i: [0, 78] },
    OVERSHOOT_BACK: { o: [3.2, 28], i: [0, 75] },
    PUSH_WHIP: { o: [0, 82], i: [4.5, 18] },
    CATCH_WHIP: { o: [4.5, 18], i: [0, 82] },
    WHIP_SYMM: { o: [0, 82], i: [0, 82] },
    EXIT_FAST: { o: [0, 70], i: [4.0, 18] },
    ANTICIPATE: { o: [0, 75], i: [3.5, 22] },
    SPRING_SNAP: { o: [4.8, 14], i: [0, 88] },
    CAMERA_GLIDE: { o: [0, 68], i: [0, 72] },
    WHIP_PAN: { o: [0, 85], i: [4.8, 15] },
    LINEAR: 'LINEAR',
    HOLD: 'HOLD'
  };

  // Quy doi CSS cubic-bezier(x1, y1, x2, y2) -> { o: [speedOut, infOut], i: [speedIn, infIn] }
  S.cubicToEase = function (x1, y1, x2, y2) {
    var cx1 = Math.max(0.001, Math.min(1, Number(x1)));
    var cy1 = Number(y1);
    var cx2 = Math.max(0, Math.min(0.999, Number(x2)));
    var cy2 = Number(y2);
    var infOut = Math.max(0.1, Math.min(100, cx1 * 100));
    var infIn = Math.max(0.1, Math.min(100, (1 - cx2) * 100));
    var spOut = (cx1 > 0.001) ? (cy1 / cx1) : (cy1 === 0 ? 0 : (cy1 > 0 ? 10 : -10));
    var spIn = ((1 - cx2) > 0.001) ? ((1 - cy2) / (1 - cx2)) : ((1 - cy2) === 0 ? 0 : ((1 - cy2) > 0 ? 10 : -10));
    spOut = Math.max(-12, Math.min(12, Math.round(spOut * 1000) / 1000));
    spIn = Math.max(-12, Math.min(12, Math.round(spIn * 1000) / 1000));
    infOut = Math.round(infOut * 1000) / 1000;
    infIn = Math.round(infIn * 1000) / 1000;
    return { o: [spOut, infOut], i: [spIn, infIn] };
  };

  function dimsOf(v) { return (v instanceof Array) ? v.length : 1; }
  function zeros(n) {
    var a = [];
    for (var k = 0; k < n; k++) a.push([0, 0]);
    return a;
  }
  S.zeros = zeros;

  // keys = [[frame, value], [frame, value, 'PRESET'], ...]
  // BAT BUOC: goi setTemporalEaseAtKey TRUOC setInterpolationTypeAtKey.
  S.anim = function (prop, keys, opts) {
    opts = opts || {};
    var i, d, idx = [];
    if (!keys || keys.length === 0) return prop;

    for (i = 0; i < keys.length; i++) {
      prop.setValueAtTime(S.t(keys[i][0]), keys[i][1]);
    }
    for (i = 0; i < keys.length; i++) {
      idx.push(prop.nearestKeyIndex(S.t(keys[i][0])));
    }

    var spatial = false;
    try { spatial = prop.isSpatial; } catch (e) { spatial = false; }
    var nd = spatial ? 1 : dimsOf(prop.value);

    var inE = [], outE = [], inT = [], outT = [];
    for (i = 0; i < keys.length; i++) {
      inE.push(null);
      outE.push(null);
      inT.push(KeyframeInterpolationType.BEZIER);
      outT.push(KeyframeInterpolationType.BEZIER);
    }

    for (i = 1; i < keys.length; i++) {
      var pre = keys[i][2] || 'BRAND';
      var P = (typeof pre === 'object' && pre !== null && pre.o && pre.i) ? pre : S.EASE[pre];
      if (P === undefined) {
        S.report.warnings.push('Khong co preset ease: ' + pre + ', dung BRAND');
        P = S.EASE.BRAND;
      }
      var dt = S.t(keys[i][0] - keys[i - 1][0]);
      if (P === 'LINEAR' || dt <= 0) {
        outT[i - 1] = KeyframeInterpolationType.LINEAR;
        inT[i] = KeyframeInterpolationType.LINEAR;
        continue;
      }
      if (P === 'HOLD') {
        outT[i - 1] = KeyframeInterpolationType.HOLD;
        inT[i] = KeyframeInterpolationType.HOLD;
        continue;
      }

      var a = keys[i - 1][1], b = keys[i][1], avg = [];
      if (spatial) {
        var sq = 0;
        for (d = 0; d < a.length; d++) {
          var diff = (b[d] !== undefined ? b[d] : 0) - (a[d] !== undefined ? a[d] : 0);
          sq += diff * diff;
        }
        avg.push(Math.sqrt(sq) / dt);
      } else if (a instanceof Array) {
        for (d = 0; d < nd; d++) {
          avg.push((a[d] !== undefined && b[d] !== undefined) ? (b[d] - a[d]) / dt : 0);
        }
      } else {
        avg.push((b - a) / dt);
      }

      var oArr = [], iArr = [];
      for (d = 0; d < nd; d++) {
        oArr.push(new KeyframeEase(P.o[0] * avg[d], Math.max(0.1, Math.min(100, P.o[1]))));
        iArr.push(new KeyframeEase(P.i[0] * avg[d], Math.max(0.1, Math.min(100, P.i[1]))));
      }
      outE[i - 1] = oArr;
      inE[i] = iArr;
    }

    for (i = 0; i < keys.length; i++) {
      var k = idx[i];
      var flat = [];
      for (var d2 = 0; d2 < nd; d2++) flat.push(new KeyframeEase(0, 33.333333));
      var ie = inE[i] || flat;
      var oe = outE[i] || flat;

      if (inT[i] === KeyframeInterpolationType.BEZIER || outT[i] === KeyframeInterpolationType.BEZIER) {
        try {
          prop.setTemporalEaseAtKey(k, ie, oe);
        } catch (e1) {
          S.report.warnings.push('ease ' + prop.name + ' k' + k + ': ' + e1);
        }
      }
      // Dat kieu noi suy SAU setTemporalEaseAtKey
      try {
        prop.setInterpolationTypeAtKey(k, inT[i], outT[i]);
      } catch (e2) {
        S.report.warnings.push('interp ' + prop.name + ' k' + k + ': ' + e2);
      }

      if (spatial && !opts.keepSpatialCurve) {
        try {
          var z = (keys[i][1] instanceof Array && keys[i][1].length === 3) ? [0, 0, 0] : [0, 0];
          prop.setSpatialAutoBezierAtKey(k, false);
          prop.setSpatialContinuousAtKey(k, false);
          prop.setSpatialTangentsAtKey(k, z, z);
        } catch (e3) { }
      }
    }
    return prop;
  };

  // Phien ban nhan thoi gian theo giay: [[sec, val], [sec, val, 'PRESET']]
  S.animSec = function (prop, keysSec, opts) {
    var fKeys = [];
    for (var i = 0; i < keysSec.length; i++) {
      var row = [S.f(keysSec[i][0]), keysSec[i][1]];
      if (keysSec[i].length >= 3) row.push(keysSec[i][2]);
      fKeys.push(row);
    }
    return S.anim(prop, fKeys, opts);
  };

  // =========================================================================
  // 3. PROJECT, CONTROL & TRANSFORMS
  // =========================================================================
  S.folder = function (name, parent) {
    var f = app.project.items.addFolder(name);
    if (parent) f.parentFolder = parent;
    return f;
  };

  S.comp = function (name, w, h, sec, folder, bgKey) {
    var cw = w || S.W;
    var ch = h || S.H;
    var dur = sec || 10;
    var c = app.project.items.addComp(name, cw, ch, 1, dur, S.FPS);
    if (folder) c.parentFolder = folder;
    c.bgColor = S.rgb(bgKey || 'bg');
    S.report.comps.push(name);
    return c;
  };

  S.makeControl = function (folder) {
    var c = S.comp('CONTROL', 400, 200, 1, folder, 'bg');
    c.comment = 'Bang mau theme ' + S.THEME_NAME + '. Doi mau o null BRAND de dong bo toan bo du an.';
    var n = c.layers.addNull(c.duration);
    n.name = 'BRAND';
    S.report.layers++;
    for (var i = 0; i < S.COLOR_KEYS.length; i++) {
      var key = S.COLOR_KEYS[i];
      var fx = n.property('ADBE Effect Parade').addProperty('ADBE Color Control');
      fx.name = key;
      fx.property(1).setValue(S.rgb(key));
    }
    S.CONTROL = c;
    return c;
  };

  S.colorExpr = function (key) {
    return 'comp("CONTROL").layer("BRAND").effect("' + key + '")(1)';
  };

  S.linkColor = function (prop, colorKey) {
    prop.setValue(S.rgb(colorKey));
    if (S.CONTROL && isThemeKey(colorKey)) {
      prop.expression = S.colorExpr(colorKey);
    }
    return prop;
  };

  S.tr = function (layer, mn) {
    return layer.property('ADBE Transform Group').property(mn);
  };

  S.setT = function (layer, opts) {
    if (!opts) return layer;
    if (opts.threeD) layer.threeDLayer = true;
    // CRITICAL EffectCraft/AE: gan parent TRUOC khi dat pos/scale/rot,
    // vi gan parent sau se doi pos comp-space thanh toa do lech (-parent.pos).
    if (opts.parent) layer.parent = opts.parent;
    if (opts.anchor) S.tr(layer, 'ADBE Anchor Point').setValue(opts.anchor);
    if (opts.pos) S.tr(layer, 'ADBE Position').setValue(opts.pos);
    if (opts.scale !== undefined) {
      if (opts.scale instanceof Array) {
        S.tr(layer, 'ADBE Scale').setValue(opts.scale);
      } else {
        S.tr(layer, 'ADBE Scale').setValue(layer.threeDLayer ? [opts.scale, opts.scale, opts.scale] : [opts.scale, opts.scale]);
      }
    }
    if (opts.rot !== undefined) S.tr(layer, 'ADBE Rotate Z').setValue(opts.rot);
    if (opts.rotX !== undefined && layer.threeDLayer) S.tr(layer, 'ADBE Rotate X').setValue(opts.rotX);
    if (opts.rotY !== undefined && layer.threeDLayer) S.tr(layer, 'ADBE Rotate Y').setValue(opts.rotY);
    if (opts.rotZ !== undefined) S.tr(layer, 'ADBE Rotate Z').setValue(opts.rotZ);
    if (opts.opacity !== undefined) S.tr(layer, 'ADBE Opacity').setValue(opts.opacity);
    if (opts.motionBlur && S.QUALITY !== 'draft') {
      try { layer.motionBlur = true; } catch (eMbL) { }
    }
    if (opts.inPoint !== undefined) layer.inPoint = opts.inPoint;
    if (opts.outPoint !== undefined) layer.outPoint = opts.outPoint;
    return layer;
  };

  S.nul = function (comp, name, opts) {
    var n = comp.layers.addNull(comp.duration);
    n.name = name || 'NULL';
    S.report.layers++;
    S.setT(n, { anchor: [0, 0], pos: [0, 0] });
    if (opts) S.setT(n, opts);
    return n;
  };

  S.place = function (parent, child, opts) {
    opts = opts || {};
    var L = parent.layers.add(child);
    L.name = opts.name || child.name;
    S.report.layers++;
    if (opts.parent) L.parent = opts.parent;
    S.setT(L, {
      anchor: [child.width / 2, child.height / 2],
      pos: opts.pos || [parent.width / 2, parent.height / 2]
    });
    if (opts.start !== undefined) L.startTime = opts.start;
    if (opts.scale !== undefined) S.setT(L, { scale: opts.scale });
    if (opts.opacity !== undefined) S.setT(L, { opacity: opts.opacity });
    if (opts.inPoint !== undefined) L.inPoint = opts.inPoint;
    if (opts.outPoint !== undefined) L.outPoint = opts.outPoint;
    S.report.placements.push({
      parent: parent.name,
      child: child.name,
      layer: L.name,
      start: opts.start || 0
    });
    return L;
  };

  // =========================================================================
  // 4. SHAPE ENGINE (LOW-LEVEL HELPER)
  // =========================================================================
  S.grp = function (L, key) {
    return L.property('ADBE Root Vectors Group').property(key);
  };

  S.addShapeItem = function (L, it, k) {
    var root = L.property('ADBE Root Vectors Group');
    var g = root.addProperty('ADBE Vector Group');
    g.name = it.name || (it.t + '_' + ((k || 0) + 1));
    var gi = L.property('ADBE Root Vectors Group').numProperties;
    var C = function () { return S.grp(L, gi).property('ADBE Vectors Group'); };
    var s;

    if (it.t === 'rect') {
      s = C().addProperty('ADBE Vector Shape - Rect');
      s.property('ADBE Vector Rect Size').setValue(it.size);
      s.property('ADBE Vector Rect Roundness').setValue(it.round || 0);
    } else if (it.t === 'ellipse') {
      s = C().addProperty('ADBE Vector Shape - Ellipse');
      s.property('ADBE Vector Ellipse Size').setValue(it.size);
    } else if (it.t === 'path') {
      s = C().addProperty('ADBE Vector Shape - Group');
      var sh = new Shape();
      sh.vertices = it.v;
      sh.inTangents = it.i || zeros(it.v.length);
      sh.outTangents = it.o || zeros(it.v.length);
      sh.closed = (it.closed !== false);
      s.property('ADBE Vector Shape').setValue(sh);
    }

    if (it.stroke) {
      C().addProperty('ADBE Vector Graphic - Stroke');
      var si = C().numProperties;
      var ST = function () { return C().property(si); };
      S.linkColor(ST().property('ADBE Vector Stroke Color'), it.stroke);
      ST().property('ADBE Vector Stroke Width').setValue(it.sw !== undefined ? it.sw : 2);
      ST().property('ADBE Vector Stroke Line Cap').setValue(it.cap || 2);
      ST().property('ADBE Vector Stroke Line Join').setValue(it.join || 2);
      if (it.strokeOp !== undefined) ST().property('ADBE Vector Stroke Opacity').setValue(it.strokeOp);
      if (it.dash) {
        try {
          ST().property('ADBE Vector Stroke Dashes').addProperty('ADBE Vector Stroke Dash 1');
          ST().property('ADBE Vector Stroke Dashes').property('ADBE Vector Stroke Dash 1').setValue(it.dash[0]);
          ST().property('ADBE Vector Stroke Dashes').addProperty('ADBE Vector Stroke Gap 1');
          ST().property('ADBE Vector Stroke Dashes').property('ADBE Vector Stroke Gap 1').setValue(it.dash[1]);
        } catch (eDash) {
          S.report.warnings.push('dash ' + L.name + ': ' + eDash);
        }
      }
    }

    if (it.fill) {
      var fl = C().addProperty('ADBE Vector Graphic - Fill');
      S.linkColor(fl.property('ADBE Vector Fill Color'), it.fill);
      if (it.fillOp !== undefined) fl.property('ADBE Vector Fill Opacity').setValue(it.fillOp);
    }

    if (it.trim) {
      var tm = C().addProperty('ADBE Vector Filter - Trim');
      tm.property('ADBE Vector Trim Start').setValue(it.trim[0]);
      tm.property('ADBE Vector Trim End').setValue(it.trim[1]);
    }

    var gt = S.grp(L, gi).property('ADBE Vector Transform Group');
    if (it.anchor) gt.property('ADBE Vector Anchor').setValue(it.anchor);
    gt.property('ADBE Vector Position').setValue(it.pos || [0, 0]);
    if (it.rot !== undefined) gt.property('ADBE Vector Rotation').setValue(it.rot);
    if (it.scale) gt.property('ADBE Vector Scale').setValue(it.scale);
    if (it.op !== undefined) gt.property('ADBE Vector Group Opacity').setValue(it.op);
    return gi;
  };

  S.shape = function (comp, name, items, opts) {
    var L = comp.layers.addShape();
    L.name = name || 'SHAPE';
    S.report.layers++;
    S.setT(L, { anchor: [0, 0], pos: [0, 0] });
    for (var k = items.length - 1; k >= 0; k--) {
      S.addShapeItem(L, items[k], k);
    }
    if (opts) S.setT(L, opts);
    return L;
  };

  S.item = function (L, key, what) {
    var g = S.grp(L, key);
    if (!g) throw new Error('Khong co nhom "' + key + '" trong ' + L.name);
    var C = g.property('ADBE Vectors Group');
    var T = g.property('ADBE Vector Transform Group');
    if (what === 'pos') return T.property('ADBE Vector Position');
    if (what === 'scale') return T.property('ADBE Vector Scale');
    if (what === 'rot') return T.property('ADBE Vector Rotation');
    if (what === 'op') return T.property('ADBE Vector Group Opacity');
    if (what === 'anchor') return T.property('ADBE Vector Anchor');
    for (var k = 1; k <= C.numProperties; k++) {
      var p = C.property(k), mn = p.matchName;
      if (what === 'size' && mn === 'ADBE Vector Shape - Rect') return p.property('ADBE Vector Rect Size');
      if (what === 'round' && mn === 'ADBE Vector Shape - Rect') return p.property('ADBE Vector Rect Roundness');
      if (what === 'size' && mn === 'ADBE Vector Shape - Ellipse') return p.property('ADBE Vector Ellipse Size');
      if (what === 'trimEnd' && mn === 'ADBE Vector Filter - Trim') return p.property('ADBE Vector Trim End');
      if (what === 'trimStart' && mn === 'ADBE Vector Filter - Trim') return p.property('ADBE Vector Trim Start');
      if (what === 'path' && mn === 'ADBE Vector Shape - Group') return p.property('ADBE Vector Shape');
    }
    throw new Error('Khong tim thay "' + what + '" trong ' + L.name + '#' + key);
  };

  function applyDropShadow(layer, opts) {
    opts = opts || {};
    try {
      var fx = layer.property('ADBE Effect Parade').addProperty('ADBE Drop Shadow');
      fx.property(1).setValue([0, 0, 0]);
      fx.property(2).setValue(opts.shadowOp !== undefined ? opts.shadowOp : 90);
      fx.property(3).setValue(opts.shadowDir !== undefined ? opts.shadowDir : 180);
      fx.property(4).setValue(opts.shadowDist !== undefined ? opts.shadowDist : 16);
      fx.property(5).setValue(opts.shadowBlur !== undefined ? opts.shadowBlur : 36);
      return fx;
    } catch (e) {
      S.report.warnings.push('Drop Shadow khong kha dung tren ' + layer.name + ': ' + e);
      return null;
    }
  }

  function applyTrackMatte(targetL, matteL, matteType) {
    matteL.moveBefore(targetL);
    try {
      if (typeof targetL.setTrackMatte === 'function') {
        targetL.setTrackMatte(matteL, matteType);
      } else {
        targetL.trackMatteType = matteType;
      }
    } catch (eTm) {
      try {
        targetL.trackMatteType = matteType;
      } catch (eTm2) {
        S.report.warnings.push('trackMatte ' + targetL.name + ': ' + eTm2);
      }
    }
    matteL.enabled = false;
  }

  function escapeExprStr(s) {
    var out = '';
    for (var i = 0; i < s.length; i++) {
      var ch = s.charAt(i);
      if (ch === '\\') out += '\\\\';
      else if (ch === '"') out += '\\"';
      else if (ch === '\n') out += '\\n';
      else if (ch === '\r') out += '\\r';
      else if (ch === '\t') out += '\\t';
      else out += ch;
    }
    return out;
  }

  function fileBaseName(p) {
    if (!p) return 'missing_media';
    var s = String(p);
    var idx1 = s.lastIndexOf('/');
    var idx2 = s.lastIndexOf('\\');
    var idx = idx1 > idx2 ? idx1 : idx2;
    return idx >= 0 ? s.substring(idx + 1) : s;
  }

  // =========================================================================
  // 5. PILLAR 1 — SAAS UI DEMO
  // =========================================================================

  // opts: { name, pos, w, h, round, fill, fillOp, stroke, sw, strokeOp, shadow,
  //         inSec, inDur, animType ('rise'|'scale'|'fade'|'none'), ease, parent }
  S.roundedCard = function (comp, opts) {
    opts = opts || {};
    var w = opts.w || 420;
    var h = opts.h || 240;
    var round = opts.round !== undefined ? opts.round : 20;
    var strokeKey = (opts.stroke === false) ? null : (opts.stroke || 'border');
    var itemDef = {
      name: 'card_rect',
      t: 'rect',
      size: [w, h],
      round: round,
      fill: opts.fill || 'surface',
      fillOp: opts.fillOp !== undefined ? opts.fillOp : 100
    };
    if (strokeKey) {
      itemDef.stroke = strokeKey;
      itemDef.sw = opts.sw !== undefined ? opts.sw : 1.5;
      if (opts.strokeOp !== undefined) itemDef.strokeOp = opts.strokeOp;
    }
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var L = S.shape(comp, opts.name || 'UI_Card', [itemDef], {
      pos: pos,
      parent: opts.parent || null
    });
    if (opts.shadow) applyDropShadow(L, opts);

    if (opts.inSec !== undefined && opts.animType !== 'none') {
      var t0 = opts.inSec;
      var dur = opts.inDur !== undefined ? opts.inDur : 0.45;
      var ease = opts.ease || 'BRAND';
      var animType = opts.animType || 'rise';
      if (animType === 'scale') {
        S.animSec(S.tr(L, 'ADBE Scale'), [[t0, [90, 90]], [t0 + dur, [100, 100], ease]]);
        S.animSec(S.tr(L, 'ADBE Opacity'), [[t0, 0], [t0 + dur * 0.6, 100, 'SOFT']]);
      } else if (animType === 'fade') {
        S.animSec(S.tr(L, 'ADBE Opacity'), [[t0, 0], [t0 + dur, 100, ease]]);
      } else {
        S.animSec(S.tr(L, 'ADBE Position'), [[t0, [pos[0], pos[1] + 40]], [t0 + dur, pos, ease]]);
        S.animSec(S.tr(L, 'ADBE Opacity'), [[t0, 0], [t0 + dur * 0.65, 100, 'SOFT']]);
      }
    }
    return L;
  };

  // Khung cua so SaaS gom parent vao 1 Null goc de de di chuyen / tilt 3D.
  // opts: { name, pos, w, h, round, url, fill, topbarFill, border, shadow, threeD, inSec, inDur, parent }
  S.browserWindow = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'BrowserWindow';
    var w = opts.w || 1360;
    var h = opts.h || 780;
    var topH = opts.topbarH || 54;
    var round = opts.round !== undefined ? opts.round : 18;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];

    var root = S.nul(comp, name + '_ROOT', {
      pos: pos,
      threeD: !!opts.threeD,
      parent: opts.parent || null
    });

    var body = S.shape(comp, name + '_Body', [
      {
        name: 'window_bg',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: opts.fill || 'surface',
        stroke: opts.border || 'border',
        sw: 1.5
      }
    ], { pos: [0, 0], parent: root, threeD: !!opts.threeD });
    if (opts.shadow !== false) applyDropShadow(body, { shadowOp: 110, shadowDist: 24, shadowBlur: 54 });

    // Topbar + duong ke phan cach + 3 cham traffic lights + thanh URL
    var topY = -h / 2 + topH / 2;
    var dotX0 = -w / 2 + 28;
    var urlW = Math.min(520, Math.round(w * 0.42));
    var topItems = [
      {
        name: 'topbar_bg',
        t: 'rect',
        size: [w - 2, topH],
        round: 0,
        pos: [0, topY],
        fill: opts.topbarFill || 'surface2'
      },
      {
        name: 'topbar_divider',
        t: 'path',
        v: [[-w / 2, -h / 2 + topH], [w / 2, -h / 2 + topH]],
        closed: false,
        stroke: opts.border || 'border',
        sw: 1
      },
      { name: 'dot_red', t: 'ellipse', size: [13, 13], pos: [dotX0, topY], fill: [239, 68, 68] },
      { name: 'dot_yellow', t: 'ellipse', size: [13, 13], pos: [dotX0 + 22, topY], fill: [245, 158, 11] },
      { name: 'dot_green', t: 'ellipse', size: [13, 13], pos: [dotX0 + 44, topY], fill: [34, 197, 94] },
      {
        name: 'url_bar',
        t: 'rect',
        size: [urlW, 30],
        round: 8,
        pos: [0, topY],
        fill: opts.fill || 'surface',
        stroke: opts.border || 'border',
        sw: 1
      }
    ];
    var topbar = S.shape(comp, name + '_Topbar', topItems, {
      pos: [0, 0],
      parent: root,
      threeD: !!opts.threeD
    });

    var urlLayer = S.text(comp, {
      name: name + '_URL',
      text: opts.url || 'app.saasflow.vn/dashboard',
      size: 16,
      font: S.FONT.body,
      color: 'muted',
      just: 'C',
      pos: [0, topY + 6],
      parent: root
    });
    if (opts.threeD) urlLayer.threeDLayer = true;

    if (opts.inSec !== undefined) {
      var t0 = opts.inSec;
      var dur = opts.inDur !== undefined ? opts.inDur : 0.55;
      var p0 = opts.threeD ? [pos[0], pos[1] + 55, 0] : [pos[0], pos[1] + 55];
      var p1 = opts.threeD ? [pos[0], pos[1], 0] : pos;
      var s0 = opts.threeD ? [93, 93, 93] : [93, 93];
      var s1 = opts.threeD ? [100, 100, 100] : [100, 100];
      S.animSec(S.tr(root, 'ADBE Position'), [[t0, p0], [t0 + dur, p1, 'BRAND']]);
      S.animSec(S.tr(root, 'ADBE Scale'), [[t0, s0], [t0 + dur, s1, 'BRAND']]);
    }

    return {
      root: root,
      body: body,
      topbar: topbar,
      urlText: urlLayer,
      width: w,
      height: h,
      topbarHeight: topH
    };
  };

  // Con tro chuot vector + animation waypoints + click press + ripple (v2.0 Zero-Conflict Architecture)
  // waypoints: [{ t, x, y, click, ease, pressTarget, pressScale }]
  // opts: { name, size, fill, stroke, shadow, ease, rippleSize, rippleDur, rippleColor,
  //         scaleReveal, inSec, revealInDur, tExit, outSec, revealOutDur, parent }
  S.virtualCursor = function (comp, waypoints, opts) {
    // Ho tro ca cu phap 3 tham so (comp, waypointsArr, opts) lan 2 tham so (comp, { path/waypoints, ... })
    if (waypoints && !(waypoints instanceof Array) && typeof waypoints === 'object') {
      opts = waypoints;
      var rawPath = opts.waypoints || opts.path || [];
      var clickSet = opts.clicks || [];
      var converted = [];
      for (var pi = 0; pi < rawPath.length; pi++) {
        var rp = rawPath[pi];
        if (!rp) continue;
        if (rp instanceof Array) {
          var wt = rp[0];
          var wxy = rp[1] || [0, 0];
          var isClk = false;
          for (var ci = 0; ci < clickSet.length; ci++) {
            if (Math.abs(clickSet[ci] - wt) <= 0.12) { isClk = true; break; }
          }
          converted.push({ t: wt, x: wxy[0], y: wxy[1], ease: rp[2], click: isClk });
        } else if (typeof rp === 'object') {
          converted.push(rp);
        }
      }
      waypoints = converted;
    }
    opts = opts || {};
    if (!waypoints || !(waypoints instanceof Array) || waypoints.length === 0) return null;
    var sc = (opts.size || 28) / 28;
    var verts = [
      [0, 0],
      [0, 28 * sc],
      [7 * sc, 21.5 * sc],
      [12.5 * sc, 31 * sc],
      [16.5 * sc, 29 * sc],
      [11 * sc, 19.5 * sc],
      [20 * sc, 19.5 * sc]
    ];

    var cursor = S.shape(comp, opts.name || 'VirtualCursor', [
      {
        name: 'pointer',
        t: 'path',
        v: verts,
        closed: true,
        fill: opts.fill || [255, 255, 255],
        stroke: opts.stroke || [15, 23, 42],
        sw: 2.2,
        join: 2
      }
    ], {
      pos: [waypoints[0].x, waypoints[0].y],
      parent: opts.parent || null
    });
    if (opts.shadow !== false) applyDropShadow(cursor, { shadowOp: 120, shadowDist: 6, shadowBlur: 12 });

    var posKeys = [];
    var clickScaleKeys = [];
    var prevClickFrame = -100;
    var ripples = [];
    var ease = opts.ease || 'BRAND';
    var rippleSize = opts.rippleSize || 76;
    var rippleDur = opts.rippleDur || 0.45;
    var rippleColor = opts.rippleColor || 'primary';

    for (var i = 0; i < waypoints.length; i++) {
      var wp = waypoints[i];
      if (i === 0) {
        posKeys.push([wp.t, [wp.x, wp.y]]);
      } else {
        posKeys.push([wp.t, [wp.x, wp.y], wp.ease || ease]);
      }
      if (wp.click) {
        // Click press tren Vector Group Scale (tach biet hoan toan voi Layer Scale)
        // Bao dam moi keyframe cach nhau >= 2 frames (S.f(t) > prevFrame)
        var f0 = S.f(wp.t - 0.02);
        if (f0 < 0) f0 = 0;
        if (f0 <= prevClickFrame + 1) f0 = prevClickFrame + 2;
        var f1 = S.f(wp.t + 0.07);
        if (f1 <= f0 + 1) f1 = f0 + 2;
        var f2 = S.f(wp.t + 0.19);
        if (f2 <= f1 + 1) f2 = f1 + 2;

        if (clickScaleKeys.length > 0) {
          clickScaleKeys.push([f0, [100, 100], 'LINEAR']);
        } else {
          clickScaleKeys.push([f0, [100, 100]]);
        }
        clickScaleKeys.push([f1, [82, 82], 'SNAP']);
        clickScaleKeys.push([f2, [100, 100], 'BRAND']);
        prevClickFrame = f2;

        // Dong bo nhun nut UI (pressTarget: 1 Layer hoac mang Layers)
        if (wp.pressTarget) {
          var targets = (wp.pressTarget instanceof Array) ? wp.pressTarget : [wp.pressTarget];
          var pScale = wp.pressScale !== undefined ? wp.pressScale : 92;
          var pRatio = pScale / 100;
          for (var ti = 0; ti < targets.length; ti++) {
            var tgt = targets[ti];
            if (!tgt) continue;
            try {
              var tScaleProp = S.tr(tgt, 'ADBE Scale');
              var rawVal = tScaleProp.value;
              var is3D = !!tgt.threeDLayer || (rawVal instanceof Array && rawVal.length >= 3);
              var baseSc, pressedSc;
              if (is3D) {
                var bx = (rawVal instanceof Array && rawVal.length >= 1) ? rawVal[0] : 100;
                var by = (rawVal instanceof Array && rawVal.length >= 2) ? rawVal[1] : bx;
                var bz = (rawVal instanceof Array && rawVal.length >= 3) ? rawVal[2] : bx;
                baseSc = [bx, by, bz];
                pressedSc = [bx * pRatio, by * pRatio, bz * pRatio];
              } else {
                var b2x = (rawVal instanceof Array && rawVal.length >= 1) ? rawVal[0] : 100;
                var b2y = (rawVal instanceof Array && rawVal.length >= 2) ? rawVal[1] : b2x;
                baseSc = [b2x, b2y];
                pressedSc = [b2x * pRatio, b2y * pRatio];
              }
              S.animSec(tScaleProp, [
                [Math.max(0, wp.t - 0.02), baseSc],
                [wp.t + 0.07, pressedSc, 'SNAP'],
                [wp.t + 0.20, baseSc, 'BRAND']
              ]);
            } catch (ePress) {
              S.report.warnings.push('pressTarget ' + (tgt.name || 'layer') + ': ' + ePress);
            }
          }
        }

        var rip = S.shape(comp, (opts.name || 'Cursor') + '_Ripple_' + (ripples.length + 1), [
          {
            name: 'ring',
            t: 'ellipse',
            size: [rippleSize, rippleSize],
            stroke: rippleColor,
            sw: 3
          }
        ], {
          pos: [wp.x, wp.y],
          parent: opts.parent || null
        });
        rip.moveAfter(cursor);
        S.animSec(S.tr(rip, 'ADBE Scale'), [[wp.t, [18, 18]], [wp.t + rippleDur, [120, 120], 'MASK']]);
        S.animSec(S.tr(rip, 'ADBE Opacity'), [[wp.t, 95], [wp.t + rippleDur, 0, 'SOFT']]);
        rip.inPoint = Math.max(0, wp.t);
        rip.outPoint = Math.min(comp.duration, wp.t + rippleDur + 0.05);
        ripples.push(rip);
      }
    }

    if (posKeys.length > 1) {
      S.animSec(S.tr(cursor, 'ADBE Position'), posKeys);
    }
    if (clickScaleKeys.length > 0) {
      S.anim(S.item(cursor, 'pointer', 'scale'), clickScaleKeys);
    }

    // Layer ADBE Scale chi lo Scale Reveal In (0->100) va Reveal Out (100->0)
    var doRevealIn = (opts.scaleReveal !== false);
    var tEnter = Math.max(0, opts.inSec !== undefined ? opts.inSec : waypoints[0].t);
    var revealInDur = opts.revealInDur !== undefined ? opts.revealInDur : 0.28;
    var tExit = opts.tExit !== undefined ? opts.tExit : opts.outSec;
    var revealOutDur = opts.revealOutDur !== undefined ? opts.revealOutDur : 0.25;
    var layerScaleKeys = [];

    if (doRevealIn) {
      layerScaleKeys.push([tEnter, [0, 0]]);
      layerScaleKeys.push([tEnter + revealInDur, [100, 100], 'OVERSHOOT']);
      cursor.inPoint = tEnter;
    } else if (opts.inSec !== undefined) {
      cursor.inPoint = tEnter;
    }

    if (tExit !== undefined && tExit !== null) {
      var exitStart = tExit;
      if (doRevealIn && S.f(exitStart) <= S.f(tEnter + revealInDur) + 1) {
        exitStart = S.t(S.f(tEnter + revealInDur) + 2);
      }
      if (layerScaleKeys.length > 0) {
        layerScaleKeys.push([exitStart, [100, 100], 'LINEAR']);
      } else {
        layerScaleKeys.push([exitStart, [100, 100]]);
      }
      layerScaleKeys.push([exitStart + revealOutDur, [0, 0], 'EXIT']);
      cursor.outPoint = Math.min(comp.duration, exitStart + revealOutDur + 0.05);
    }

    if (layerScaleKeys.length > 0) {
      S.animSec(S.tr(cursor, 'ADBE Scale'), layerScaleKeys);
    }

    return { cursor: cursor, ripples: ripples };
  };

  // So lieu nhay bang ADBE Slider Control + expression prefix/suffix + label
  // opts: { name, pos, from, to, tStart, tEnd, decimals, prefix, suffix, label,
  //         valueSize, labelSize, valueColor, labelColor, just, ease, parent }
  S.kpiCounter = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'KPI';
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var fromVal = opts.from !== undefined ? opts.from : 0;
    var toVal = opts.to !== undefined ? opts.to : 100;
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var tEnd = opts.tEnd !== undefined ? opts.tEnd : (tStart + 1.2);
    var dec = opts.decimals !== undefined ? opts.decimals : 0;
    var prefix = opts.prefix || '';
    var suffix = opts.suffix || '';
    var valSize = opts.valueSize || 64;
    var just = opts.just || 'L';

    var initStr = prefix + (dec > 0 ? toVal.toFixed(dec) : Math.round(toVal)) + suffix;
    var valLayer = S.text(comp, {
      name: name + '_Value',
      text: initStr,
      size: valSize,
      font: opts.font || S.FONT.head,
      color: opts.valueColor || 'text',
      just: just,
      pos: pos,
      parent: opts.parent || null
    });

    var sliderFx = valLayer.property('ADBE Effect Parade').addProperty('ADBE Slider Control');
    sliderFx.name = 'Counter';
    var sliderProp = sliderFx.property(1);
    S.animSec(sliderProp, [[tStart, fromVal], [tEnd, toVal, opts.ease || 'MASK']]);

    var pEsc = prefix.replace(/\\/g, '\\\\').replace(/"/g, '\\"');
    var sEsc = suffix.replace(/\\/g, '\\\\').replace(/"/g, '\\"');
    var expr;
    if (dec > 0) {
      expr = 'var v = effect("Counter")(1).value;\n' +
        '"' + pEsc + '" + v.toFixed(' + dec + ') + "' + sEsc + '";';
    } else {
      expr = 'var v = Math.round(effect("Counter")(1).value);\n' +
        'var s = "" + v;\n' +
        'var out = "";\n' +
        'var neg = false;\n' +
        'if (s.charAt(0) == "-") { neg = true; s = s.substring(1); }\n' +
        'for (var i = 0; i < s.length; i++) {\n' +
        '  if (i > 0 && (s.length - i) % 3 == 0) out += ",";\n' +
        '  out += s.charAt(i);\n' +
        '}\n' +
        '"' + pEsc + '" + (neg ? "-" : "") + out + "' + sEsc + '";';
    }
    valLayer.property('ADBE Text Properties').property('ADBE Text Document').expression = expr;

    var labelLayer = null;
    if (opts.label) {
      var lblSize = opts.labelSize || 22;
      labelLayer = S.text(comp, {
        name: name + '_Label',
        text: opts.label,
        size: lblSize,
        font: S.FONT.body,
        color: opts.labelColor || 'muted',
        just: just,
        pos: [pos[0], pos[1] + Math.round(valSize * 0.62) + 14],
        parent: opts.parent || null
      });
    }

    return { valueLayer: valLayer, labelLayer: labelLayer, slider: sliderProp };
  };

  // Luoi card bento co stagger cascade
  // items: [{ col, row, colSpan, rowSpan, title, subtitle, fill, stroke, name }]
  S.bentoGrid = function (comp, items, opts) {
    opts = opts || {};
    var cols = opts.cols || 2;
    var gap = opts.gap !== undefined ? opts.gap : 24;
    var cellW = opts.cardW || 380;
    var cellH = opts.cardH || 220;
    var origin = opts.pos || [comp.width / 2, comp.height / 2];
    var inSec = opts.inSec !== undefined ? opts.inSec : 0;
    var stagger = opts.staggerSec !== undefined ? opts.staggerSec : 0.12;
    var inDur = opts.inDur !== undefined ? opts.inDur : 0.45;

    var root = S.nul(comp, (opts.name || 'BentoGrid') + '_ROOT', {
      pos: origin,
      parent: opts.parent || null
    });

    // Tinh tong so hang de can giua luoi quanh root
    var maxRow = 1;
    var i, it, cIdx, rIdx, cs, rs;
    for (i = 0; i < items.length; i++) {
      it = items[i];
      rIdx = it.row !== undefined ? it.row : Math.floor(i / cols);
      rs = it.rowSpan || 1;
      if (rIdx + rs > maxRow) maxRow = rIdx + rs;
    }
    var totalW = cols * cellW + (cols - 1) * gap;
    var totalH = maxRow * cellH + (maxRow - 1) * gap;

    var cards = [];
    for (i = 0; i < items.length; i++) {
      it = items[i];
      cIdx = it.col !== undefined ? it.col : (i % cols);
      rIdx = it.row !== undefined ? it.row : Math.floor(i / cols);
      cs = it.colSpan || 1;
      rs = it.rowSpan || 1;

      var w = cs * cellW + (cs - 1) * gap;
      var h = rs * cellH + (rs - 1) * gap;
      var cx = -totalW / 2 + cIdx * (cellW + gap) + w / 2;
      var cy = -totalH / 2 + rIdx * (cellH + gap) + h / 2;
      var tCard = inSec + i * stagger;

      var cardL = S.roundedCard(comp, {
        name: it.name || ('BentoCard_' + (i + 1)),
        pos: [cx, cy],
        w: w,
        h: h,
        round: opts.round !== undefined ? opts.round : 18,
        fill: it.fill || opts.fill || 'surface2',
        stroke: it.stroke !== undefined ? it.stroke : (opts.stroke || 'border'),
        shadow: !!opts.shadow,
        inSec: tCard,
        inDur: inDur,
        animType: opts.animType || 'rise',
        parent: root
      });

      var titleL = null;
      var subL = null;
      if (it.title) {
        titleL = S.text(comp, {
          name: (it.name || ('BentoCard_' + (i + 1))) + '_Title',
          text: it.title,
          size: it.titleSize || 24,
          font: S.FONT.semi,
          color: it.titleColor || 'text',
          just: 'L',
          pos: [-w / 2 + 28, -h / 2 + 44],
          parent: cardL
        });
      }
      if (it.subtitle) {
        subL = S.text(comp, {
          name: (it.name || ('BentoCard_' + (i + 1))) + '_Sub',
          text: it.subtitle,
          size: it.subtitleSize || 18,
          font: S.FONT.body,
          color: it.subtitleColor || 'muted',
          just: 'L',
          pos: [-w / 2 + 28, -h / 2 + 78],
          parent: cardL
        });
      }

      cards.push({
        layer: cardL,
        titleLayer: titleL,
        subtitleLayer: subL,
        center: [cx, cy],
        w: w,
        h: h,
        inSec: tCard
      });
    }

    return { root: root, cards: cards, totalW: totalW, totalH: totalH };
  };

  // Khung hien thi anh/video UI that (v2.0) — ho tro mediaCache, fallback placeholder 0-crash,
  // Drop Shadow dat tren shadowBg, Alpha Matte bo goc, optional macOS topbar, 3D tilt, zoomTo.
  // opts: { name, pos, w, h, round, fit ('cover'|'contain'), fill, border, sw, shadow,
  //         topbar, topbarH, topbarFill, url, threeD, tilt, inSec, inDur, mediaStart, zoomTo, parent }
  S.realUiFrame = function (comp, mediaPath, opts) {
    opts = opts || {};
    var name = opts.name || 'RealUiFrame';
    var w = opts.w || 1280;
    var h = opts.h || 720;
    var round = opts.round !== undefined ? opts.round : 18;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var fit = opts.fit || 'cover';
    var use3D = !!opts.threeD;
    var hasTopbar = !!opts.topbar;
    var topH = hasTopbar ? (opts.topbarH || 46) : 0;
    var contentW = w;
    var contentH = h - topH;
    var contentCy = topH / 2;

    // 1. Import media qua S._mediaCache + ImportOptions an toan
    // CRITICAL EffectCraft 0.17: new File(p).exists stub luon tra ve false!
    // KHONG bao gio doc f.exists; goi thang app.project.importFile(io) trong try/catch!
    var footageItem = null;
    var isPlaceholder = false;
    if (!mediaPath) {
      S.report.warnings.push('realUiFrame: mediaPath rong, dung placeholder');
      isPlaceholder = true;
    } else {
      footageItem = S._mediaCache[mediaPath];
      if (!footageItem) {
        try {
          var io = new ImportOptions(new File(mediaPath));
          try {
            io.importAs = ImportAsType.FOOTAGE;
            io.sequence = false;
          } catch (eIo) { }
          footageItem = app.project.importFile(io);
          if (footageItem) {
            S._mediaCache[mediaPath] = footageItem;
          } else {
            S.report.warnings.push('realUiFrame: importFile tra ve null cho "' + mediaPath + '", dung placeholder');
            isPlaceholder = true;
          }
        } catch (eImp) {
          S.report.warnings.push('realUiFrame: loi import "' + mediaPath + '": ' + eImp);
          isPlaceholder = true;
        }
      }
    }

    // 2. Root Null
    var rootPos = use3D ? [pos[0], pos[1], (pos.length >= 3 ? pos[2] : 0)] : [pos[0], pos[1]];
    var root = S.nul(comp, name + '_ROOT', {
      pos: rootPos,
      threeD: use3D,
      parent: opts.parent || null
    });

    // 3. shadowBg (dat Drop Shadow tren shadowBg, KHONG dat tren mediaL)
    var shadowBg = S.shape(comp, name + '_ShadowBg', [
      {
        name: 'shadow_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: opts.fill || 'surface'
      }
    ], {
      pos: use3D ? [0, 0, 0] : [0, 0],
      parent: root,
      threeD: use3D
    });
    if (opts.shadow !== false) {
      applyDropShadow(shadowBg, {
        shadowOp: opts.shadowOp !== undefined ? opts.shadowOp : 110,
        shadowDist: opts.shadowDist !== undefined ? opts.shadowDist : 24,
        shadowBlur: opts.shadowBlur !== undefined ? opts.shadowBlur : 54
      });
    }

    // 4. mediaL (footage that hoac placeholder sach)
    var mediaL;
    var placeholderLabel = null;
    if (!isPlaceholder && footageItem) {
      mediaL = comp.layers.add(footageItem);
      mediaL.name = name + '_Media';
      S.report.layers++;
      if (use3D) mediaL.threeDLayer = true;
      mediaL.parent = root;

      var fw = footageItem.width || contentW;
      var fh = footageItem.height || contentH;
      var sx = (contentW / fw) * 100;
      var sy = (contentH / fh) * 100;
      var sc = (fit === 'contain') ? Math.min(sx, sy) : Math.max(sx, sy);

      S.setT(mediaL, {
        anchor: [fw / 2, fh / 2],
        pos: use3D ? [0, contentCy, 0] : [0, contentCy],
        scale: use3D ? [sc, sc, 100] : [sc, sc]
      });
      if (opts.mediaStart !== undefined) mediaL.startTime = opts.mediaStart;
    } else {
      mediaL = S.roundedCard(comp, {
        name: name + '_Placeholder',
        pos: use3D ? [0, contentCy, 0] : [0, contentCy],
        w: contentW,
        h: contentH,
        round: round,
        fill: opts.fill || 'surface2',
        stroke: false,
        animType: 'none',
        parent: root
      });
      if (use3D) mediaL.threeDLayer = true;
    }

    // 5. Alpha Matte bo goc cho mediaL
    var matteL = S.shape(comp, name + '_Matte', [
      {
        name: 'matte_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: [255, 255, 255]
      }
    ], {
      pos: use3D ? [0, 0, 0] : [0, 0],
      parent: root,
      threeD: use3D
    });
    applyTrackMatte(mediaL, matteL, TrackMatteType.ALPHA);

    if (isPlaceholder) {
      placeholderLabel = S.text(comp, {
        name: name + '_PlaceholderLabel',
        text: fileBaseName(mediaPath),
        size: 22,
        font: S.FONT.semi,
        color: 'muted',
        just: 'C',
        pos: use3D ? [0, contentCy + 8, 0] : [0, contentCy + 8],
        parent: root
      });
      if (use3D) placeholderLabel.threeDLayer = true;
    }

    // 6. Optional macOS topbar
    var topbarL = null;
    var topbarMatte = null;
    var urlLayer = null;
    if (hasTopbar) {
      var topY = -h / 2 + topH / 2;
      var dotX0 = -w / 2 + 24;
      var topItems = [
        {
          name: 'topbar_bg',
          t: 'rect',
          size: [w, topH],
          round: 0,
          pos: [0, topY],
          fill: opts.topbarFill || 'surface2'
        },
        {
          name: 'topbar_divider',
          t: 'path',
          v: [[-w / 2, -h / 2 + topH], [w / 2, -h / 2 + topH]],
          closed: false,
          stroke: opts.border || 'border',
          sw: 1
        },
        { name: 'dot_red', t: 'ellipse', size: [12, 12], pos: [dotX0, topY], fill: [239, 68, 68] },
        { name: 'dot_yellow', t: 'ellipse', size: [12, 12], pos: [dotX0 + 20, topY], fill: [245, 158, 11] },
        { name: 'dot_green', t: 'ellipse', size: [12, 12], pos: [dotX0 + 40, topY], fill: [34, 197, 94] }
      ];
      topbarL = S.shape(comp, name + '_Topbar', topItems, {
        pos: use3D ? [0, 0, 0] : [0, 0],
        parent: root,
        threeD: use3D
      });
      topbarMatte = S.shape(comp, name + '_TopbarMatte', [
        {
          name: 'top_matte_rect',
          t: 'rect',
          size: [w, h],
          round: round,
          fill: [255, 255, 255]
        }
      ], {
        pos: use3D ? [0, 0, 0] : [0, 0],
        parent: root,
        threeD: use3D
      });
      applyTrackMatte(topbarL, topbarMatte, TrackMatteType.ALPHA);

      var urlStr = opts.url || (typeof opts.topbar === 'object' ? opts.topbar.url : null);
      if (urlStr) {
        urlLayer = S.text(comp, {
          name: name + '_URL',
          text: urlStr,
          size: 15,
          font: S.FONT.body,
          color: 'muted',
          just: 'C',
          pos: use3D ? [0, topY + 5, 0] : [0, topY + 5],
          parent: root
        });
        if (use3D) urlLayer.threeDLayer = true;
      }
    }

    // 7. Vien borderL dat phia tren matteL
    var borderL = S.shape(comp, name + '_Border', [
      {
        name: 'border_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        stroke: opts.border || 'border',
        sw: opts.sw !== undefined ? opts.sw : 1.5
      }
    ], {
      pos: use3D ? [0, 0, 0] : [0, 0],
      parent: root,
      threeD: use3D
    });

    // 8. Entrance animation (inSec)
    if (opts.inSec !== undefined) {
      var t0 = opts.inSec;
      var inDur = opts.inDur !== undefined ? opts.inDur : 0.55;
      var p0 = use3D ? [rootPos[0], rootPos[1] + 55, rootPos[2]] : [rootPos[0], rootPos[1] + 55];
      var s0 = use3D ? [93, 93, 93] : [93, 93];
      var s1 = use3D ? [100, 100, 100] : [100, 100];
      S.animSec(S.tr(root, 'ADBE Position'), [[t0, p0], [t0 + inDur, rootPos, 'BRAND']]);
      S.animSec(S.tr(root, 'ADBE Scale'), [[t0, s0], [t0 + inDur, s1, 'BRAND']]);
    }

    // 9. 3D Tilt (static hoac animated)
    if (use3D && opts.tilt) {
      var tl = opts.tilt;
      if (tl.tStart !== undefined) {
        var tlDur = tl.dur !== undefined ? tl.dur : 0.6;
        var tlEase = tl.ease || 'BRAND';
        if (tl.rotX !== undefined) {
          S.animSec(S.tr(root, 'ADBE Rotate X'), [[tl.tStart, tl.fromRotX || 0], [tl.tStart + tlDur, tl.rotX, tlEase]]);
        }
        if (tl.rotY !== undefined) {
          S.animSec(S.tr(root, 'ADBE Rotate Y'), [[tl.tStart, tl.fromRotY || 0], [tl.tStart + tlDur, tl.rotY, tlEase]]);
        }
        if (tl.rotZ !== undefined) {
          S.animSec(S.tr(root, 'ADBE Rotate Z'), [[tl.tStart, tl.fromRotZ || 0], [tl.tStart + tlDur, tl.rotZ, tlEase]]);
        }
      } else {
        if (tl.rotX !== undefined) S.tr(root, 'ADBE Rotate X').setValue(tl.rotX);
        if (tl.rotY !== undefined) S.tr(root, 'ADBE Rotate Y').setValue(tl.rotY);
        if (tl.rotZ !== undefined) S.tr(root, 'ADBE Rotate Z').setValue(tl.rotZ);
      }
    }

    // 10. Optional zoomTo: { tStart, dur, scale, targetPos ([lx, ly]), ease, tEnd, holdDur, resetDur }
    if (opts.zoomTo) {
      var z = opts.zoomTo;
      var zStart = z.tStart !== undefined ? z.tStart : 0;
      var zDur = z.dur !== undefined ? z.dur : 0.55;
      var zScale = z.scale !== undefined ? z.scale : 145;
      var zEase = z.ease || 'BRAND';
      var zRatio = zScale / 100;
      var lx = (z.targetPos && z.targetPos.length >= 1) ? z.targetPos[0] : 0;
      var ly = (z.targetPos && z.targetPos.length >= 2) ? z.targetPos[1] : 0;

      var zPosTarget = use3D
        ? [rootPos[0] - lx * zRatio, rootPos[1] - ly * zRatio, rootPos[2]]
        : [rootPos[0] - lx * zRatio, rootPos[1] - ly * zRatio];
      var zScaleBase = use3D ? [100, 100, 100] : [100, 100];
      var zScaleTarget = use3D ? [zScale, zScale, zScale] : [zScale, zScale];

      var zPosKeys = [[zStart, rootPos], [zStart + zDur, zPosTarget, zEase]];
      var zScaleKeys = [[zStart, zScaleBase], [zStart + zDur, zScaleTarget, zEase]];

      var zResetStart = (z.tEnd !== undefined) ? z.tEnd : (z.holdDur !== undefined ? (zStart + zDur + z.holdDur) : null);
      if (zResetStart !== null) {
        var rDur = z.resetDur !== undefined ? z.resetDur : zDur;
        zPosKeys.push([zResetStart, zPosTarget, 'LINEAR']);
        zPosKeys.push([zResetStart + rDur, rootPos, zEase]);
        zScaleKeys.push([zResetStart, zScaleTarget, 'LINEAR']);
        zScaleKeys.push([zResetStart + rDur, zScaleBase, zEase]);
      }
      S.animSec(S.tr(root, 'ADBE Position'), zPosKeys);
      S.animSec(S.tr(root, 'ADBE Scale'), zScaleKeys);
    }

    return {
      root: root,
      shadowBg: shadowBg,
      media: mediaL,
      matte: matteL,
      border: borderL,
      topbar: topbarL,
      urlText: urlLayer,
      placeholderLabel: placeholderLabel,
      isPlaceholder: isPlaceholder,
      width: w,
      height: h,
      topbarHeight: topH
    };
  };

  // Spotlight / Callout Zoom (v2.0): scrim toi khoet lo bang ALPHA_INVERTED + vien sang Trim Paths + label pill
  // opts: { name, targetPos, w, h, round, tStart, tEnd, inDur, outDur, scrimColor, scrimOp,
  //         borderColor, sw, glow, glowRadius, glowIntensity, label, labelPos ('top'|'bottom'),
  //         labelW, labelH, labelSize, labelColor, labelBg, parent }
  S.calloutZoom = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'CalloutZoom';
    var targetPos = opts.targetPos || [comp.width / 2, comp.height / 2];
    var w = opts.w || 420;
    var h = opts.h || 180;
    var round = opts.round !== undefined ? opts.round : 16;
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var tEnd = opts.tEnd !== undefined ? opts.tEnd : (tStart + 2.5);
    var inDur = opts.inDur !== undefined ? opts.inDur : 0.35;
    var outDur = opts.outDur !== undefined ? opts.outDur : 0.30;
    var scrimOp = opts.scrimOp !== undefined ? opts.scrimOp : 62;
    var borderColor = opts.borderColor || 'primary';
    var sw = opts.sw !== undefined ? opts.sw : 3.5;

    var inCut = Math.max(0, tStart);
    var outCut = Math.min(comp.duration, tEnd + outDur + 0.05);
    var allLayers = [];

    // 1. Scrim phu toan comp
    var scrimL = S.shape(comp, name + '_Scrim', [
      {
        name: 'scrim_rect',
        t: 'rect',
        size: [comp.width, comp.height],
        round: 0,
        fill: opts.scrimColor || [0, 0, 0]
      }
    ], {
      pos: [comp.width / 2, comp.height / 2],
      parent: opts.parent || null
    });
    S.animSec(S.tr(scrimL, 'ADBE Opacity'), [
      [tStart, 0],
      [tStart + inDur, scrimOp, 'SOFT'],
      [tEnd, scrimOp, 'LINEAR'],
      [tEnd + outDur, 0, 'SOFT']
    ]);
    allLayers.push(scrimL);

    // 2. holeMatte khoet lo tai targetPos (ALPHA_INVERTED)
    var holeMatte = S.shape(comp, name + '_HoleMatte', [
      {
        name: 'hole_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: [255, 255, 255]
      }
    ], {
      pos: targetPos,
      parent: opts.parent || null
    });
    applyTrackMatte(scrimL, holeMatte, TrackMatteType.ALPHA_INVERTED);
    S.animSec(S.tr(holeMatte, 'ADBE Scale'), [
      [tStart, [92, 92]],
      [tStart + inDur, [100, 100], 'BRAND']
    ]);
    allLayers.push(holeMatte);

    // 3. Ring vien sang + Trim Paths 0->100 (MASK) + optional ADBE Glo2
    var ring = S.shape(comp, name + '_Ring', [
      {
        name: 'ring_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        stroke: borderColor,
        sw: sw,
        trim: [0, 0]
      }
    ], {
      pos: targetPos,
      parent: opts.parent || null
    });
    S.animSec(S.item(ring, 'ring_rect', 'trimEnd'), [
      [tStart, 0],
      [tStart + inDur + 0.10, 100, 'MASK']
    ]);
    S.animSec(S.tr(ring, 'ADBE Opacity'), [
      [tStart, 0],
      [tStart + 0.12, 100, 'SOFT'],
      [tEnd, 100, 'LINEAR'],
      [tEnd + outDur, 0, 'SOFT']
    ]);
    if (opts.glow !== false) {
      try {
        var glFx = ring.property('ADBE Effect Parade').addProperty('ADBE Glo2');
        glFx.property(2).setValue(opts.glowRadius !== undefined ? opts.glowRadius : 22);
        glFx.property(3).setValue(opts.glowIntensity !== undefined ? opts.glowIntensity : 0.8);
      } catch (eGl) {
        S.report.warnings.push('Glow khong kha dung tren ' + ring.name);
      }
    }
    allLayers.push(ring);

    // 4. Optional label pill (top hoac bottom)
    var labelRoot = null;
    var labelBg = null;
    var labelText = null;
    if (opts.label) {
      var lblStr = String(opts.label);
      var lblSize = opts.labelSize || 20;
      var pillW = opts.labelW || Math.max(140, Math.round(lblStr.length * lblSize * 0.62) + 44);
      var pillH = opts.labelH || Math.round(lblSize * 2.1);
      var labelPos = opts.labelPos || 'top';
      var lblY = (labelPos === 'bottom')
        ? (targetPos[1] + h / 2 + pillH / 2 + 16)
        : (targetPos[1] - h / 2 - pillH / 2 - 16);

      labelRoot = S.nul(comp, name + '_Label_ROOT', {
        pos: [targetPos[0], lblY],
        parent: opts.parent || null
      });
      labelBg = S.roundedCard(comp, {
        name: name + '_LabelBg',
        pos: [0, 0],
        w: pillW,
        h: pillH,
        round: Math.round(pillH / 2),
        fill: opts.labelBg || borderColor,
        stroke: false,
        animType: 'none',
        parent: labelRoot
      });
      labelText = S.text(comp, {
        name: name + '_LabelText',
        text: lblStr,
        size: lblSize,
        font: S.FONT.bold,
        color: opts.labelColor || [255, 255, 255],
        just: 'C',
        pos: [0, Math.round(lblSize * 0.34)],
        parent: labelRoot
      });

      S.animSec(S.tr(labelRoot, 'ADBE Scale'), [
        [tStart + 0.08, [86, 86]],
        [tStart + inDur + 0.08, [100, 100], 'OVERSHOOT']
      ]);
      var lblOpKeys = [
        [tStart + 0.08, 0],
        [tStart + inDur, 100, 'SOFT'],
        [tEnd, 100, 'LINEAR'],
        [tEnd + outDur, 0, 'SOFT']
      ];
      S.animSec(S.tr(labelBg, 'ADBE Opacity'), lblOpKeys);
      S.animSec(S.tr(labelText, 'ADBE Opacity'), lblOpKeys);

      allLayers.push(labelRoot);
      allLayers.push(labelBg);
      allLayers.push(labelText);
    }

    // 5. Cat inPoint / outPoint sach tren moi layer
    for (var li = 0; li < allLayers.length; li++) {
      allLayers[li].inPoint = inCut;
      allLayers[li].outPoint = outCut;
    }

    return {
      scrim: scrimL,
      holeMatte: holeMatte,
      ring: ring,
      labelRoot: labelRoot,
      labelBg: labelBg,
      labelText: labelText
    };
  };

  // O nhap prompt AI co hieu ung go chu LINEAR + caret nhay/an + focusRing + sparkle + nut Gui (v2.0)
  // opts: { name, pos, w, h, round, text, tStart, tTypeStart, typeDur, caretHideSec, fontSize,
  //         leading, fill, border, focusColor, textColor, sparkleColor, sendLabel, sendW, sendH,
  //         sendColor, sendFontSize, shadow, inSec, inDur, parent }
  S.promptBox = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'PromptBox';
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var w = opts.w || 920;
    var h = opts.h || 84;
    var round = opts.round !== undefined ? opts.round : 22;
    var rawText = (opts.promptText !== undefined) ? opts.promptText : opts.text;
    var fullText = rawText !== undefined ? String(rawText) : 'Phân tích doanh thu quý 4...';
    var fontSize = opts.fontSize || 24;
    var leading = Math.max(opts.leading || 0, Math.round(fontSize * 1.32));

    var tStart = (opts.tIn !== undefined) ? opts.tIn : ((opts.tStart !== undefined) ? opts.tStart : (opts.inSec !== undefined ? opts.inSec : 0));
    var tTypeStart = opts.tTypeStart !== undefined ? opts.tTypeStart : (tStart + 0.45);
    var tTypeEnd;
    if (opts.tTypeEnd !== undefined) {
      tTypeEnd = opts.tTypeEnd;
    } else {
      var typeDur = opts.typeDur !== undefined ? opts.typeDur : Math.max(0.8, fullText.length * 0.045);
      tTypeEnd = tTypeStart + typeDur;
    }
    var caretHideSec = opts.caretHideSec !== undefined ? opts.caretHideSec : (opts.tSubmit !== undefined ? opts.tSubmit : (tTypeEnd + 0.6));

    var sendW = opts.sendW || 96;
    var sendH = opts.sendH || Math.min(54, h - 24);
    var sendLocalX = w / 2 - sendW / 2 - 18;

    // 1. Root Null
    var root = S.nul(comp, name + '_ROOT', {
      pos: pos,
      parent: opts.parent || null
    });

    // 2. Box card nen
    var boxCard = S.roundedCard(comp, {
      name: name + '_Box',
      pos: [0, 0],
      w: w,
      h: h,
      round: round,
      fill: opts.fill || 'surface',
      stroke: opts.border || 'border',
      sw: 1.5,
      shadow: opts.shadow !== false,
      animType: 'none',
      parent: root
    });

    // 3. Focus ring (opacity 0->100 tai tTypeStart)
    var focusRing = S.shape(comp, name + '_FocusRing', [
      {
        name: 'focus_rect',
        t: 'rect',
        size: [w + 4, h + 4],
        round: round + 2,
        stroke: opts.focusColor || 'primary',
        sw: 2.5
      }
    ], {
      pos: [0, 0],
      parent: root
    });
    S.animSec(S.tr(focusRing, 'ADBE Opacity'), [
      [Math.max(0, tTypeStart - 0.15), 0],
      [tTypeStart, 100, 'SOFT']
    ]);

    // 4. Icon sparkle 4 canh ben trai
    var sr = opts.sparkleSize || 13;
    var sk = sr * 0.55;
    var sparkle = S.shape(comp, name + '_Sparkle', [
      {
        name: 'star4',
        t: 'path',
        v: [[0, -sr], [sr, 0], [0, sr], [-sr, 0]],
        i: [[0, sk], [-sk, 0], [0, -sk], [sk, 0]],
        o: [[0, sk], [-sk, 0], [0, -sk], [sk, 0]],
        closed: true,
        fill: opts.sparkleColor || 'accent'
      }
    ], {
      pos: [-w / 2 + 34, 0],
      parent: root
    });

    // 5. Text layer + ADBE Slider Control 'TypeChars' (LINEAR) + expression caret + emoji guard
    var textL = S.text(comp, {
      name: name + '_Text',
      text: fullText,
      size: fontSize,
      leading: leading,
      font: opts.font || S.FONT.body,
      color: opts.textColor || 'text',
      just: 'L',
      pos: [-w / 2 + 64, Math.round(fontSize * 0.34)],
      parent: root
    });

    var sliderFx = textL.property('ADBE Effect Parade').addProperty('ADBE Slider Control');
    sliderFx.name = 'TypeChars';
    var sliderProp = sliderFx.property(1);
    S.animSec(sliderProp, [
      [tTypeStart, 0],
      [tTypeEnd, fullText.length, 'LINEAR']
    ]);

    var escapedFull = escapeExprStr(fullText);
    var expr =
      'var full = "' + escapedFull + '";\n' +
      'var n = Math.floor(effect("TypeChars")(1).value);\n' +
      'if (n < 0) n = 0;\n' +
      'if (n > full.length) n = full.length;\n' +
      'if (n > 0 && n < full.length) {\n' +
      '  var cc = full.charCodeAt(n - 1);\n' +
      '  if (cc >= 0xD800 && cc <= 0xDBFF) n = n + 1;\n' +
      '}\n' +
      'var caret = "";\n' +
      'if (time >= ' + tStart + ' && time < ' + caretHideSec + ') {\n' +
      '  if (time >= ' + tTypeStart + ' && time < ' + tTypeEnd + ') {\n' +
      '    caret = "|";\n' +
      '  } else {\n' +
      '    caret = (Math.floor(time * 2) % 2 == 0) ? "|" : "";\n' +
      '  }\n' +
      '}\n' +
      'full.slice(0, n) + caret;';
    textL.property('ADBE Text Properties').property('ADBE Text Document').expression = expr;

    // 6. Nut Gui (sendRoot Null tai [w/2 - sendW/2 - 18, 0], parent root)
    var sendRoot = S.nul(comp, name + '_SendBtn_ROOT', {
      pos: [sendLocalX, 0],
      parent: root
    });
    S.roundedCard(comp, {
      name: name + '_SendBtn_Bg',
      pos: [0, 0],
      w: sendW,
      h: sendH,
      round: Math.round(sendH * 0.35),
      fill: opts.sendColor || 'primary',
      stroke: false,
      animType: 'none',
      parent: sendRoot
    });
    S.text(comp, {
      name: name + '_SendBtn_Label',
      text: opts.sendLabel || 'Gửi',
      size: opts.sendFontSize || 18,
      font: S.FONT.bold,
      color: [255, 255, 255],
      just: 'C',
      pos: [0, 6],
      parent: sendRoot
    });

    var inT = (opts.tIn !== undefined) ? opts.tIn : opts.inSec;
    if (inT !== undefined) {
      var inD = opts.inDur !== undefined ? opts.inDur : 0.45;
      S.animSec(S.tr(root, 'ADBE Position'), [[inT, [pos[0], pos[1] + 28]], [inT + inD, pos, 'BRAND']]);
      S.animSec(S.tr(root, 'ADBE Scale'), [[inT, [94, 94]], [inT + inD, [100, 100], 'BRAND']]);
    }

    return {
      root: root,
      boxCard: boxCard,
      focusRing: focusRing,
      sparkle: sparkle,
      textLayer: textL,
      slider: sliderProp,
      sendBtn: sendRoot,
      sendBtnCompPos: [pos[0] + sendLocalX, pos[1]]
    };
  };

  // Bong bong chat User / AI tu tinh chieu cao + avatar + pop-in muot (v2.0)
  // opts: { name, role ('user'|'ai'), text, pos, w, h, maxW, fontSize, leading, padX, padY,
  //         round, avatarSize, avatarLabel, avatarColor, fill, stroke, textColor, shadow,
  //         tStart, inDur, animateIn, parent }
  S.chatBubble = function (comp, opts) {
    opts = opts || {};
    var role = opts.role || 'ai';
    var isUser = (role === 'user');
    var name = opts.name || (isUser ? 'ChatUser' : 'ChatAI');
    var str = opts.text !== undefined ? String(opts.text) : '';
    var fontSize = opts.fontSize || 22;
    var leading = Math.max(opts.leading || 0, Math.round(fontSize * 1.38));
    var padX = opts.padX !== undefined ? opts.padX : 26;
    var padY = opts.padY !== undefined ? opts.padY : 18;

    var lines = str.replace(/\r\n?/g, '\n').split('\n');
    var lineCount = Math.max(1, lines.length);
    var maxLineLen = 0;
    for (var i = 0; i < lines.length; i++) {
      if (lines[i].length > maxLineLen) maxLineLen = lines[i].length;
    }

    var maxW = opts.maxW || 720;
    var w = opts.w || Math.min(maxW, Math.max(220, Math.round(maxLineLen * fontSize * 0.56) + padX * 2));
    var h = opts.h || (lineCount * leading + padY * 2);
    var round = opts.round !== undefined ? opts.round : 20;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var tStart = (opts.tIn !== undefined) ? opts.tIn : (opts.tStart !== undefined ? opts.tStart : 0);
    var inDur = opts.inDur !== undefined ? opts.inDur : 0.42;

    var avSize = opts.avatarSize || 44;
    var avGap = 14;
    var align = opts.align || 'edge';
    // Mac dinh 'edge': user pos la mep phai-giua, ai pos la mep trai-giua (khong tran khung)
    var centerPos = [pos[0], pos[1]];
    if (align === 'edge') {
      centerPos[0] = isUser ? (pos[0] - avSize - avGap - w / 2) : (pos[0] + avSize + avGap + w / 2);
    }

    var root = S.nul(comp, name + '_ROOT', {
      pos: centerPos,
      parent: opts.parent || null
    });

    // Avatar vong tron + chu ('AI' / 'B')
    var avX = isUser ? (w / 2 + avGap + avSize / 2) : (-w / 2 - avGap - avSize / 2);
    var avY = -h / 2 + avSize / 2;
    var avItem = {
      name: 'avatar_bg',
      t: 'ellipse',
      size: [avSize, avSize],
      fill: opts.avatarColor || (isUser ? 'surface2' : 'primary')
    };
    if (isUser) {
      avItem.stroke = 'border';
      avItem.sw = 1.5;
    }
    var avatar = S.shape(comp, name + '_Avatar', [avItem], {
      pos: [avX, avY],
      parent: root
    });
    var avatarText = S.text(comp, {
      name: name + '_AvatarText',
      text: opts.avatarLabel || (isUser ? 'B' : 'AI'),
      size: 16,
      font: S.FONT.bold,
      color: isUser ? 'text' : [255, 255, 255],
      just: 'C',
      pos: [0, 6],
      parent: avatar
    });

    var bubbleCard = S.roundedCard(comp, {
      name: name + '_Card',
      pos: [0, 0],
      w: w,
      h: h,
      round: round,
      fill: opts.fill || (isUser ? 'primary' : 'surface2'),
      stroke: opts.stroke !== undefined ? opts.stroke : (isUser ? false : 'border'),
      sw: 1.5,
      shadow: opts.shadow !== false,
      animType: 'none',
      parent: root
    });

    var textL = S.text(comp, {
      name: name + '_Text',
      text: str,
      size: fontSize,
      leading: leading,
      font: opts.font || S.FONT.body,
      color: opts.textColor || (isUser ? [255, 255, 255] : 'text'),
      just: 'L',
      pos: [-w / 2 + padX, -h / 2 + padY + Math.round(fontSize * 0.82)],
      parent: root
    });

    if (opts.animateIn !== false) {
      S.animSec(S.tr(root, 'ADBE Scale'), [
        [tStart, [90, 90]],
        [tStart + inDur, [100, 100], 'OVERSHOOT']
      ]);
      S.animSec(S.tr(root, 'ADBE Position'), [
        [tStart, [centerPos[0], centerPos[1] + 18]],
        [tStart + inDur, centerPos, 'BRAND']
      ]);
      var opKeys = [
        [tStart, 0],
        [tStart + inDur * 0.65, 100, 'SOFT']
      ];
      S.animSec(S.tr(bubbleCard, 'ADBE Opacity'), opKeys);
      S.animSec(S.tr(textL, 'ADBE Opacity'), opKeys);
      S.animSec(S.tr(avatar, 'ADBE Opacity'), opKeys);
      S.animSec(S.tr(avatarText, 'ADBE Opacity'), opKeys);
      if (tStart > 0) {
        root.inPoint = tStart;
        bubbleCard.inPoint = tStart;
        textL.inPoint = tStart;
        avatar.inPoint = tStart;
        avatarText.inPoint = tStart;
      }
    }

    return {
      root: root,
      bubbleCard: bubbleCard,
      textLayer: textL,
      avatar: avatar,
      avatarText: avatarText,
      w: w,
      h: h
    };
  };

  // Vien trang thai AI dang suy nghi (v2.0): pillBg + 3 dot layers rieng animate Keyframe thuan lech pha 0.14s
  // + statusText + cat inPoint/outPoint sach 100% tren toan bo layer.
  // opts: { name, pos, w, h, text, tStart, tEnd, inDur, outDur, dotSize, dotColor, fill, border,
  //         textColor, fontSize, shadow, parent }
  S.aiThinkingPill = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'AIThinking';
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var labelStr = opts.text !== undefined ? String(opts.text) : 'AI dang phan tich...';
    var fontSize = opts.fontSize || 19;
    var w = opts.w || Math.max(240, Math.round(labelStr.length * fontSize * 0.56) + 104);
    var h = opts.h || 54;
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var tEnd = opts.tEnd !== undefined ? opts.tEnd : (tStart + 1.8);
    var inDur = opts.inDur !== undefined ? opts.inDur : 0.25;
    var outDur = opts.outDur !== undefined ? opts.outDur : 0.22;

    var inCut = Math.max(0, tStart);
    var outCut = Math.min(comp.duration, tEnd + outDur + 0.05);
    var allLayers = [];

    var root = S.nul(comp, name + '_ROOT', {
      pos: pos,
      parent: opts.parent || null
    });
    allLayers.push(root);

    var pillBg = S.roundedCard(comp, {
      name: name + '_Bg',
      pos: [0, 0],
      w: w,
      h: h,
      round: Math.round(h / 2),
      fill: opts.fill || 'surface2',
      stroke: opts.border || 'border',
      sw: 1.5,
      shadow: opts.shadow !== false,
      animType: 'none',
      parent: root
    });
    allLayers.push(pillBg);

    var fadeOpKeys = [
      [tStart, 0],
      [tStart + inDur, 100, 'SOFT'],
      [tEnd, 100, 'LINEAR'],
      [tEnd + outDur, 0, 'SOFT']
    ];
    S.animSec(S.tr(pillBg, 'ADBE Opacity'), fadeOpKeys);
    S.animSec(S.tr(root, 'ADBE Scale'), [
      [tStart, [92, 92]],
      [tStart + inDur, [100, 100], 'OVERSHOOT'],
      [tEnd, [100, 100], 'LINEAR'],
      [tEnd + outDur, [94, 94], 'EXIT']
    ]);

    // 3 dot layers rieng (dot_1..3) animate bang Keyframe thuan S.animSec lech pha 0.14s
    var dots = [];
    var dotSize = opts.dotSize || 10;
    var dotX0 = -w / 2 + 28;
    var dotSpacing = 18;
    var phaseStep = 0.14;
    var cyclePeriod = 0.72;
    var bounceUp = 0.16;
    var bounceDown = 0.34;

    for (var d = 0; d < 3; d++) {
      var dx = dotX0 + d * dotSpacing;
      var dotL = S.shape(comp, name + '_Dot_' + (d + 1), [
        {
          name: 'dot',
          t: 'ellipse',
          size: [dotSize, dotSize],
          fill: opts.dotColor || 'primary'
        }
      ], {
        pos: [dx, 0],
        parent: root
      });

      var dPosKeys = [];
      var dScaleKeys = [];
      var prevF = -100;
      var cycT = tStart + d * phaseStep;
      while (cycT < tEnd) {
        var tA = cycT;
        var tB = cycT + bounceUp;
        var tC = cycT + bounceDown;
        var fA = S.f(tA);
        var fB = S.f(tB);
        var fC = S.f(tC);
        if (fA > prevF && fB > fA && fC > fB) {
          if (dPosKeys.length > 0) {
            dPosKeys.push([tA, [dx, 0], 'LINEAR']);
            dScaleKeys.push([tA, [85, 85], 'LINEAR']);
          } else {
            dPosKeys.push([tA, [dx, 0]]);
            dScaleKeys.push([tA, [85, 85]]);
          }
          dPosKeys.push([tB, [dx, -7], 'BRAND']);
          dPosKeys.push([tC, [dx, 0], 'SOFT']);
          dScaleKeys.push([tB, [120, 120], 'BRAND']);
          dScaleKeys.push([tC, [85, 85], 'SOFT']);
          prevF = fC;
        }
        cycT += cyclePeriod;
      }

      if (dPosKeys.length >= 2) {
        S.animSec(S.tr(dotL, 'ADBE Position'), dPosKeys);
        S.animSec(S.tr(dotL, 'ADBE Scale'), dScaleKeys);
      }
      S.animSec(S.tr(dotL, 'ADBE Opacity'), fadeOpKeys);
      dots.push(dotL);
      allLayers.push(dotL);
    }

    var statusText = S.text(comp, {
      name: name + '_Text',
      text: labelStr,
      size: fontSize,
      font: S.FONT.semi,
      color: opts.textColor || 'muted',
      just: 'L',
      pos: [-w / 2 + 82, Math.round(fontSize * 0.34)],
      parent: root
    });
    S.animSec(S.tr(statusText, 'ADBE Opacity'), fadeOpKeys);
    allLayers.push(statusText);

    // Cat inPoint & outPoint sach tren toan bo layer
    for (var ai = 0; ai < allLayers.length; ai++) {
      allLayers[ai].inPoint = inCut;
      allLayers[ai].outPoint = outCut;
    }

    return {
      root: root,
      pillBg: pillBg,
      dots: dots,
      statusText: statusText
    };
  };

  // =========================================================================
  // 6. PILLAR 2 — KINETIC TYPOGRAPHY (CHUAN TIENG VIET)
  // =========================================================================

  // Tao text layer chuan tieng Viet:
  // - leading >= round(size * 1.32) tranh cham dau chong
  // - tu nhan doi strokeWidth khi co outer stroke (strokeOverFill = false)
  S.text = function (comp, optsOrStr, maybeOpts) {
    var opts;
    if (typeof optsOrStr === 'string') {
      opts = maybeOpts || {};
      opts.text = optsOrStr;
    } else {
      opts = optsOrStr || {};
    }
    var str = opts.text !== undefined ? String(opts.text) : '';
    var size = opts.size || 64;
    var font = opts.font || (opts.weight === 'semi' ? S.FONT.semi : S.FONT.head);
    var leading = Math.max(opts.leading || 0, Math.round(size * 1.32));

    var L = comp.layers.addText(str);
    L.name = opts.name || 'TEXT';
    S.report.layers++;

    var tp = L.property('ADBE Text Properties').property('ADBE Text Document');
    var td = tp.value;
    try { td.resetCharStyle(); } catch (e0) { }
    try { td.resetParagraphStyle(); } catch (e1) { }
    td.font = font;
    td.fontSize = size;
    td.applyFill = (opts.applyFill !== false);
    td.fillColor = S.rgb(opts.color || 'text');
    td.tracking = opts.tracking || 0;
    td.autoLeading = false;
    td.leading = leading;

    if (opts.strokeColor || (opts.strokeWidth && opts.strokeWidth > 0)) {
      td.applyStroke = true;
      td.strokeColor = S.rgb(opts.strokeColor || 'bg');
      var overFill = (opts.strokeOverFill === true);
      td.strokeOverFill = overFill;
      var baseSw = opts.strokeWidth || 4;
      // Nhan doi strokeWidth khi outer stroke (stroke nam phia sau fill)
      td.strokeWidth = overFill ? baseSw : (baseSw * 2);
    } else {
      td.applyStroke = false;
    }

    var just = opts.just || 'L';
    td.justification = (just === 'C')
      ? ParagraphJustification.CENTER_JUSTIFY
      : (just === 'R' ? ParagraphJustification.RIGHT_JUSTIFY : ParagraphJustification.LEFT_JUSTIFY);

    tp.setValue(td);

    try {
      var back = tp.value;
      var sub = false;
      var ps = back.font;
      try { sub = back.fontObject.isSubstitute; ps = back.fontObject.postScriptName; } catch (ef) { }
      if (back.font !== font || sub === true) {
        S.report.warnings.push('FONT ' + L.name + ': can ' + font + ', nhan ' + ps + (sub ? ' (thay the)' : ''));
      }
    } catch (eCheck) { }

    S.setT(L, {
      anchor: opts.anchor || [0, 0],
      pos: opts.pos || [comp.width / 2, comp.height / 2],
      opacity: opts.opacity,
      parent: opts.parent || null
    });

    S.report.texts.push({ comp: comp.name, layer: L.name, text: str, size: size, leading: leading });
    return L;
  };

  // Native ADBE Text Animator (Position Y + Opacity 0->100 + optional Blur)
  // opts: { tStart, dur, unit ('words'|'chars'|'lines'|number), offsetY, blur, mode ('start'|'offset'), ease, outStart, outDur }
  S.kineticReveal = function (layer, opts) {
    opts = opts || {};
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var dur = opts.dur !== undefined ? opts.dur : 0.7;
    var offsetY = opts.offsetY !== undefined ? opts.offsetY : 52;
    var ease = opts.ease || 'BRAND';
    var mode = opts.mode || 'start';

    var basedOn = 3; // Words mac dinh trong AE/EffectCraft
    if (typeof opts.unit === 'number') {
      basedOn = opts.unit;
    } else if (opts.unit === 'chars') {
      basedOn = 1;
    } else if (opts.unit === 'lines') {
      basedOn = 4;
    } else {
      basedOn = 3;
    }

    var animators = function () {
      return layer.property('ADBE Text Properties').property('ADBE Text Animators');
    };
    animators().addProperty('ADBE Text Animator');
    var ai = animators().numProperties;
    var A = function () { return animators().property(ai); };
    A().name = opts.name || 'SAAS_KineticReveal';

    var props = function () { return A().property('ADBE Text Animator Properties'); };
    props().addProperty('ADBE Text Position 3D').setValue([0, offsetY, 0]);
    props().addProperty('ADBE Text Opacity').setValue(0);
    if (opts.blur && opts.blur > 0) {
      try {
        props().addProperty('ADBE Text Blur').setValue([opts.blur, opts.blur]);
      } catch (eBlur) { }
    }

    A().property('ADBE Text Selectors').addProperty('ADBE Text Selector');
    var Ssel = function () { return A().property('ADBE Text Selectors').property(1); };

    try {
      var adv = Ssel().property('ADBE Text Range Advanced') || Ssel().property('advanced');
      if (adv) {
        var bProp = adv.property('ADBE Text Range Type2') || adv.property('basedOn');
        if (bProp) bProp.setValue(basedOn);
        var shProp = adv.property('ADBE Text Range Shape') || adv.property('shape');
        if (shProp) shProp.setValue(mode === 'offset' ? 2 : 1);
      }
    } catch (eAdv) {
      S.report.warnings.push('kineticReveal advanced ' + layer.name + ': ' + eAdv);
    }

    if (mode === 'offset') {
      Ssel().property('ADBE Text Percent Start').setValue(0);
      Ssel().property('ADBE Text Percent End').setValue(30);
      S.animSec(Ssel().property('ADBE Text Percent Offset'), [
        [tStart, -30],
        [tStart + dur, 100, ease]
      ]);
    } else {
      var keys = [[tStart, 0], [tStart + dur, 100, ease]];
      if (opts.outStart !== undefined && opts.outStart !== null) {
        var outDur = opts.outDur !== undefined ? opts.outDur : 0.45;
        keys.push([opts.outStart, 100, 'SOFT']);
        keys.push([opts.outStart + outDur, 0, 'EXIT']);
      }
      S.animSec(Ssel().property('ADBE Text Percent Start'), keys);
    }
    return A();
  };

  // Text + Shape Alpha Matte chua du +30% chieu cao tren/duoi de khong bao gio cat dau tieng Viet.
  S.maskRiseText = function (comp, opts) {
    opts = opts || {};
    var size = opts.size || 72;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var dur = opts.dur !== undefined ? opts.dur : 0.65;
    var ease = opts.ease || 'MASK';

    var textL = S.text(comp, {
      name: opts.name || 'MaskRise_Text',
      text: opts.text || '',
      size: size,
      font: opts.font || S.FONT.head,
      color: opts.color || 'text',
      leading: opts.leading,
      just: opts.just || 'C',
      pos: pos,
      parent: opts.parent || null
    });

    // Do hop chu thuc te; co fallback neu moi truong khong do duoc
    var r = null;
    try { r = textL.sourceRectAtTime(0, false); } catch (eR) { r = null; }
    var rw = (r && r.width > 10) ? r.width : Math.max(200, (opts.text || '').length * size * 0.62);
    var rh = (r && r.height > 10) ? r.height : Math.round(size * 1.32);
    var rLeft = (r && r.width > 10) ? r.left : (opts.just === 'L' ? 0 : (opts.just === 'R' ? -rw : -rw / 2));
    var rTop = (r && r.height > 10) ? r.top : -Math.round(size * 0.85);

    // Chua du >= 30% size o ca mep tren va mep duoi de bao ve dau chong tieng Viet (E, O, U...)
    var padY = opts.padY !== undefined ? opts.padY : Math.round(size * 0.35);
    var padX = Math.round(size * 0.25);
    var boxW = rw + padX * 2;
    var boxH = rh + padY * 2;
    var matteCx = pos[0] + rLeft + rw / 2;
    var matteCy = pos[1] + rTop + rh / 2;

    var matteL = S.shape(comp, (opts.name || 'MaskRise') + '_Matte', [
      {
        name: 'matte_rect',
        t: 'rect',
        size: [boxW, boxH],
        round: 0,
        fill: [255, 255, 255]
      }
    ], {
      pos: [matteCx, matteCy],
      parent: opts.parent || null
    });

    // Dat matte ngay phia tren textL va gan TrackMatteType.ALPHA
    matteL.moveBefore(textL);
    try {
      if (typeof textL.setTrackMatte === 'function') {
        textL.setTrackMatte(matteL, TrackMatteType.ALPHA);
      } else {
        textL.trackMatteType = TrackMatteType.ALPHA;
      }
    } catch (eTm) {
      try { textL.trackMatteType = TrackMatteType.ALPHA; } catch (eTm2) {
        S.report.warnings.push('trackMatte ' + textL.name + ': ' + eTm2);
      }
    }
    matteL.enabled = false;

    var riseDist = boxH + 12;
    var pKeys = [
      [tStart, [pos[0], pos[1] + riseDist]],
      [tStart + dur, pos, ease]
    ];
    if (opts.outStart !== undefined && opts.outStart !== null) {
      var outDur = opts.outDur !== undefined ? opts.outDur : 0.45;
      pKeys.push([opts.outStart, pos, 'SOFT']);
      pKeys.push([opts.outStart + outDur, [pos[0], pos[1] + riseDist], 'EXIT']);
    }
    S.animSec(S.tr(textL, 'ADBE Position'), pKeys);

    return { text: textL, matte: matteL, box: { w: boxW, h: boxH } };
  };

  // Thanh highlight bo goc phia sau tu khoa, animate Scale X 0->100 (MASK easing)
  S.highlightPill = function (comp, opts) {
    opts = opts || {};
    var w = opts.w || 360;
    var h = opts.h || 74;
    var round = opts.round !== undefined ? opts.round : Math.round(h / 2);
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var dur = opts.dur !== undefined ? opts.dur : 0.45;

    // Anchor o mep trai de scale X no tu trai sang phai
    var L = S.shape(comp, opts.name || 'HighlightPill', [
      {
        name: 'pill',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: opts.color || 'primary',
        fillOp: opts.fillOp !== undefined ? opts.fillOp : 100
      }
    ], {
      anchor: [-w / 2, 0],
      pos: [pos[0] - w / 2, pos[1]],
      parent: opts.parent || null
    });

    if (opts.textLayer) {
      L.moveAfter(opts.textLayer);
    }

    S.animSec(S.tr(L, 'ADBE Scale'), [
      [tStart, [0, 100]],
      [tStart + dur, [100, 100], opts.ease || 'MASK']
    ]);
    return L;
  };

  // =========================================================================
  // 7. PILLAR 3 — EXPLAINER DIAGRAM & DATA VIZ
  // =========================================================================

  // Bieu do cot moc tu day len + nhan ten & so lieu
  // bars: [{ label, value, displayValue, color }]
  S.animatedBarChart = function (comp, bars, opts) {
    opts = opts || {};
    if (!bars || bars.length === 0) return null;
    var w = opts.w || 720;
    var h = opts.h || 340;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var stagger = opts.staggerSec !== undefined ? opts.staggerSec : 0.12;
    var dur = opts.dur !== undefined ? opts.dur : 0.65;
    var round = opts.round !== undefined ? opts.round : 10;

    var maxVal = opts.maxVal || 0;
    var i;
    if (!maxVal) {
      for (i = 0; i < bars.length; i++) {
        if (bars[i].value > maxVal) maxVal = bars[i].value;
      }
      if (maxVal <= 0) maxVal = 100;
    }

    var root = S.nul(comp, (opts.name || 'BarChart') + '_ROOT', {
      pos: pos,
      parent: opts.parent || null
    });

    // Truc nen + 3 duong luoi ngang
    var axisItems = [
      {
        name: 'baseline',
        t: 'path',
        v: [[-w / 2, h / 2], [w / 2, h / 2]],
        closed: false,
        stroke: opts.axisColor || 'border',
        sw: 2
      }
    ];
    for (var g = 1; g <= 3; g++) {
      var gy = h / 2 - (h * g / 3);
      axisItems.push({
        name: 'grid_' + g,
        t: 'path',
        v: [[-w / 2, gy], [w / 2, gy]],
        closed: false,
        stroke: opts.axisColor || 'border',
        sw: 1,
        strokeOp: 45
      });
    }
    var axis = S.shape(comp, (opts.name || 'BarChart') + '_Axis', axisItems, {
      pos: [0, 0],
      parent: root
    });

    var slotW = w / bars.length;
    var barW = opts.barW || Math.min(96, Math.round(slotW * 0.56));
    var barObjs = [];

    for (i = 0; i < bars.length; i++) {
      var b = bars[i];
      var ratio = Math.max(0.05, Math.min(1, b.value / maxVal));
      var barH = Math.round(ratio * (h - 24));
      var bx = -w / 2 + slotW * (i + 0.5);
      var baseY = h / 2;
      var tb = tStart + i * stagger;

      // Anchor o day cot (0, barH/2) de scale Y moc tu duoi len
      var barL = S.shape(comp, (opts.name || 'BarChart') + '_Bar_' + (i + 1), [
        {
          name: 'bar_rect',
          t: 'rect',
          size: [barW, barH],
          round: round,
          fill: b.color || (i === bars.length - 1 ? 'accent' : 'primary')
        }
      ], {
        anchor: [0, barH / 2],
        pos: [bx, baseY],
        parent: root
      });

      S.animSec(S.tr(barL, 'ADBE Scale'), [
        [tb, [100, 0]],
        [tb + dur, [100, 100], opts.ease || 'BRAND']
      ]);

      var valStr = b.displayValue !== undefined ? String(b.displayValue) : String(b.value);
      var valL = S.text(comp, {
        name: (opts.name || 'BarChart') + '_Val_' + (i + 1),
        text: valStr,
        size: opts.valueSize || 22,
        font: S.FONT.bold,
        color: opts.valueColor || 'text',
        just: 'C',
        pos: [bx, baseY - barH - 16],
        parent: root
      });
      S.animSec(S.tr(valL, 'ADBE Opacity'), [[tb + dur * 0.45, 0], [tb + dur, 100, 'SOFT']]);

      var lblL = S.text(comp, {
        name: (opts.name || 'BarChart') + '_Lbl_' + (i + 1),
        text: b.label || ('#' + (i + 1)),
        size: opts.labelSize || 20,
        font: S.FONT.body,
        color: opts.labelColor || 'muted',
        just: 'C',
        pos: [bx, baseY + 36],
        parent: root
      });
      S.animSec(S.tr(lblL, 'ADBE Opacity'), [[tb, 0], [tb + 0.35, 100, 'SOFT']]);

      barObjs.push({ bar: barL, valueLayer: valL, labelLayer: lblL });
    }

    return { root: root, axis: axis, bars: barObjs };
  };

  // Card node quy trinh (badge tron + tieu de + phu de) kem pop-in
  S.workflowNode = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'WorkflowNode';
    var w = opts.w || 300;
    var h = opts.h || 110;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];

    var root = S.nul(comp, name + '_ROOT', {
      pos: pos,
      parent: opts.parent || null
    });

    var card = S.roundedCard(comp, {
      name: name + '_Card',
      pos: [0, 0],
      w: w,
      h: h,
      round: opts.round !== undefined ? opts.round : 16,
      fill: opts.fill || 'surface',
      stroke: opts.stroke || 'border',
      sw: 1.5,
      shadow: opts.shadow !== false,
      animType: 'none',
      parent: root
    });

    var badge = S.shape(comp, name + '_Badge', [
      {
        name: 'badge_outer',
        t: 'ellipse',
        size: [42, 42],
        fill: opts.badgeColor || 'primary',
        fillOp: 22
      },
      {
        name: 'badge_dot',
        t: 'ellipse',
        size: [18, 18],
        fill: opts.badgeColor || 'primary'
      }
    ], {
      pos: [-w / 2 + 40, 0],
      parent: root
    });

    var titleL = S.text(comp, {
      name: name + '_Title',
      text: opts.title || 'Node',
      size: opts.titleSize || 24,
      font: S.FONT.bold,
      color: opts.titleColor || 'text',
      just: 'L',
      pos: [-w / 2 + 76, opts.subtitle ? -6 : 8],
      parent: root
    });

    var subL = null;
    if (opts.subtitle) {
      subL = S.text(comp, {
        name: name + '_Sub',
        text: opts.subtitle,
        size: opts.subtitleSize || 17,
        font: S.FONT.body,
        color: opts.subtitleColor || 'muted',
        just: 'L',
        pos: [-w / 2 + 76, 24],
        parent: root
      });
    }

    if (opts.tStart !== undefined) {
      var t0 = opts.tStart;
      var dur = opts.dur !== undefined ? opts.dur : 0.45;
      S.animSec(S.tr(root, 'ADBE Scale'), [[t0, [84, 84]], [t0 + dur, [100, 100], opts.ease || 'OVERSHOOT']]);
      S.animSec(S.tr(root, 'ADBE Opacity'), [[t0, 0], [t0 + dur * 0.55, 100, 'SOFT']]);
    }

    return {
      root: root,
      card: card,
      badge: badge,
      titleLayer: titleL,
      subtitleLayer: subL,
      leftAnchor: [pos[0] - w / 2, pos[1]],
      rightAnchor: [pos[0] + w / 2, pos[1]],
      topAnchor: [pos[0], pos[1] - h / 2],
      bottomAnchor: [pos[0], pos[1] + h / 2]
    };
  };

  // Duong noi vector giua 2 diem + Trim Paths End 0->100 + optional mui ten
  S.connectArrow = function (comp, p1, p2, opts) {
    opts = opts || {};
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var dur = opts.dur !== undefined ? opts.dur : 0.45;
    var sw = opts.sw !== undefined ? opts.sw : 3;
    var color = opts.color || 'primary';

    var dx = p2[0] - p1[0];
    var dy = p2[1] - p1[1];
    var curve = opts.curveOffset || 0;
    var inT = [[0, 0], [0, 0]];
    var outT = [[0, 0], [0, 0]];
    if (curve !== 0) {
      outT = [[dx * 0.35, curve], [0, 0]];
      inT = [[0, 0], [-dx * 0.35, curve]];
    }

    var itemDef = {
      name: 'wire',
      t: 'path',
      v: [p1, p2],
      i: inT,
      o: outT,
      closed: false,
      stroke: color,
      sw: sw,
      cap: 2,
      trim: [0, 0]
    };
    if (opts.dashed) itemDef.dash = opts.dashed;

    var lineL = S.shape(comp, opts.name || 'ConnectArrow', [itemDef], {
      pos: [0, 0],
      parent: opts.parent || null
    });

    var trimEnd = S.item(lineL, 'wire', 'trimEnd');
    S.animSec(trimEnd, [[tStart, 0], [tStart + dur, 100, opts.ease || 'MASK']]);

    var headL = null;
    if (opts.arrowHead !== false) {
      var ang = Math.atan2(dy, dx) * 180 / Math.PI;
      var hs = opts.arrowSize || 12;
      headL = S.shape(comp, (opts.name || 'ConnectArrow') + '_Head', [
        {
          name: 'chevron',
          t: 'path',
          v: [[-hs, -hs * 0.65], [0, 0], [-hs, hs * 0.65]],
          closed: false,
          stroke: color,
          sw: sw,
          cap: 2,
          join: 2
        }
      ], {
        pos: p2,
        rot: ang,
        parent: opts.parent || null
      });
      S.animSec(S.tr(headL, 'ADBE Opacity'), [
        [tStart + dur * 0.72, 0],
        [tStart + dur, 100, 'SNAP']
      ]);
      S.animSec(S.tr(headL, 'ADBE Scale'), [
        [tStart + dur * 0.72, [60, 60]],
        [tStart + dur, [100, 100], 'OVERSHOOT']
      ]);
    }

    return { line: lineL, head: headL };
  };

  // =========================================================================
  // 8. PILLAR 4 — LOGO REVEAL
  // =========================================================================

  // Bieu tuong vector ve net bang Trim Paths + Light Sweep/Glow + Wordmark Tracking + Tagline
  S.logoReveal = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'LogoReveal';
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var t0 = opts.tStart !== undefined ? opts.tStart : 0;
    var sz = opts.emblemSize || 128;
    var half = sz / 2;

    var root = S.nul(comp, name + '_ROOT', {
      pos: pos,
      parent: opts.parent || null
    });

    // Emblem: khung bo goc ve net + bieu tuong tia sang / luong du lieu ben trong
    var emblemL = S.shape(comp, name + '_Emblem', [
      {
        name: 'frame_fill',
        t: 'rect',
        size: [sz, sz],
        round: Math.round(sz * 0.26),
        fill: opts.emblemColor || 'primary',
        fillOp: 18
      },
      {
        name: 'frame_stroke',
        t: 'rect',
        size: [sz, sz],
        round: Math.round(sz * 0.26),
        stroke: opts.emblemColor || 'primary',
        sw: 5,
        trim: [0, 0]
      },
      {
        name: 'bolt',
        t: 'path',
        v: [
          [half * 0.12, -half * 0.52],
          [-half * 0.34, half * 0.06],
          [half * 0.04, half * 0.06],
          [-half * 0.12, half * 0.52],
          [half * 0.36, -half * 0.08],
          [-half * 0.04, -half * 0.08]
        ],
        closed: true,
        stroke: opts.accentColor || 'accent',
        sw: 4.5,
        trim: [0, 0]
      }
    ], {
      pos: [0, -76],
      parent: root
    });

    S.animSec(S.item(emblemL, 'frame_stroke', 'trimEnd'), [[t0, 0], [t0 + 0.65, 100, 'MASK']]);
    S.animSec(S.item(emblemL, 'bolt', 'trimEnd'), [[t0 + 0.22, 0], [t0 + 0.80, 100, 'BRAND']]);
    S.animSec(S.item(emblemL, 'frame_fill', 'op'), [[t0 + 0.35, 0], [t0 + 0.85, 100, 'SOFT']]);
    S.animSec(S.tr(emblemL, 'ADBE Scale'), [[t0, [86, 86]], [t0 + 0.75, [100, 100], 'BRAND']]);

    // Quet sang (CC Light Sweep hoac Glow fallback, boc try/catch an toan)
    var sweepApplied = false;
    try {
      var swFx = emblemL.property('ADBE Effect Parade').addProperty('CC Light Sweep');
      swFx.property('Direction').setValue(-30);
      swFx.property('Width').setValue(45);
      swFx.property('Sweep Intensity').setValue(65);
      S.animSec(swFx.property('Center'), [
        [t0 + 0.65, [-sz, -sz]],
        [t0 + 1.35, [sz, sz], 'SOFT']
      ]);
      sweepApplied = true;
    } catch (eSweep) { }

    if (!sweepApplied) {
      try {
        var glFx = emblemL.property('ADBE Effect Parade').addProperty('ADBE Glo2');
        glFx.property(2).setValue(24);
        S.animSec(glFx.property(3), [
          [t0 + 0.55, 0],
          [t0 + 0.90, 1.2, 'BRAND'],
          [t0 + 1.45, 0.35, 'SOFT']
        ]);
      } catch (eGlow) {
        S.report.warnings.push('Light Sweep / Glow khong kha dung tren ' + emblemL.name);
      }
    }

    // Wordmark + Tracking Animator nhe
    var wordmarkL = S.text(comp, {
      name: name + '_Wordmark',
      text: opts.brandName || 'SAASFLOW',
      size: opts.brandSize || 68,
      font: S.FONT.head,
      color: opts.textColor || 'text',
      just: 'C',
      tracking: 20,
      pos: [0, 48],
      parent: root
    });

    try {
      var wAnims = wordmarkL.property('ADBE Text Properties').property('ADBE Text Animators');
      wAnims.addProperty('ADBE Text Animator');
      var wa = wAnims.property(wAnims.numProperties);
      wa.name = 'TrackingReveal';
      var trkProp = wa.property('ADBE Text Animator Properties').addProperty('ADBE Text Tracking Amount');
      S.animSec(trkProp, [[t0 + 0.40, 110], [t0 + 1.15, 0, 'MASK']]);
    } catch (eTrk) {
      S.report.warnings.push('Tracking animator ' + wordmarkL.name + ': ' + eTrk);
    }
    S.animSec(S.tr(wordmarkL, 'ADBE Opacity'), [[t0 + 0.40, 0], [t0 + 0.85, 100, 'SOFT']]);
    S.animSec(S.tr(wordmarkL, 'ADBE Position'), [[t0 + 0.40, [0, 68]], [t0 + 1.05, [0, 48], 'BRAND']]);

    // Tagline phia duoi
    var taglineL = null;
    if (opts.tagline) {
      taglineL = S.text(comp, {
        name: name + '_Tagline',
        text: opts.tagline,
        size: opts.taglineSize || 28,
        font: S.FONT.semi,
        color: opts.mutedColor || 'muted',
        just: 'C',
        pos: [0, 108],
        parent: root
      });
      S.animSec(S.tr(taglineL, 'ADBE Opacity'), [[t0 + 0.72, 0], [t0 + 1.20, 100, 'SOFT']]);
      S.animSec(S.tr(taglineL, 'ADBE Position'), [[t0 + 0.72, [0, 126]], [t0 + 1.25, [0, 108], 'BRAND']]);
    }

    return { root: root, emblem: emblemL, wordmark: wordmarkL, tagline: taglineL };
  };

  // =========================================================================
  // 9. 3D CAMERA RIG & AUDIO SFX
  // =========================================================================

  S.cameraRig = function (comp, opts) {
    opts = opts || {};
    var cx = comp.width / 2;
    var cy = comp.height / 2;
    var orbit = S.nul(comp, (opts.name || 'CamRig') + '_Orbit', {
      pos: opts.orbitPos || [cx, cy, 0],
      threeD: true
    });

    var cam = comp.layers.addCamera(opts.name || 'Camera_Main', [cx, cy]);
    S.report.layers++;
    if (opts.zoom !== undefined) {
      try {
        cam.property('ADBE Camera Options Group').property('ADBE Camera Zoom').setValue(opts.zoom);
      } catch (eZ) { }
    }
    cam.parent = orbit;

    if (opts.posKeys) S.animSec(S.tr(orbit, 'ADBE Position'), opts.posKeys);
    if (opts.rotXKeys) S.animSec(S.tr(orbit, 'ADBE Rotate X'), opts.rotXKeys);
    if (opts.rotYKeys) S.animSec(S.tr(orbit, 'ADBE Rotate Y'), opts.rotYKeys);
    if (opts.rotZKeys) S.animSec(S.tr(orbit, 'ADBE Rotate Z'), opts.rotZKeys);

    return { camera: cam, orbit: orbit };
  };

  S.addSfx = function (comp, filePath, timeSec, gainDb) {
    if (!filePath) return null;
    var f = new File(filePath);
    var item = S._audioCache[filePath];
    if (!item) {
      try {
        item = app.project.importFile(new ImportOptions(f));
        S._audioCache[filePath] = item;
      } catch (eImp) {
        S.report.warnings.push('Khong import duoc SFX ' + filePath + ': ' + eImp);
        return null;
      }
    }
    var L = comp.layers.add(item);
    S.report.layers++;
    L.startTime = timeSec || 0;
    if (gainDb !== undefined) {
      try {
        L.property('ADBE Audio Group').property('ADBE Audio Levels').setValue([gainDb, gainDb]);
      } catch (eGain) {
        S.report.warnings.push('Khong chinh duoc gain SFX ' + filePath + ': ' + eGain);
      }
    }
    return L;
  };

  S.addImage = function (comp, filePath, opts) {
    opts = opts || {};
    if (!filePath) {
      S.report.warnings.push('Image filePath rong');
      return null;
    }
    var item = S._mediaCache[filePath];
    if (!item) {
      try {
        var io = new ImportOptions(new File(filePath));
        try { io.importAs = ImportAsType.FOOTAGE; io.sequence = false; } catch (eIo) { }
        item = app.project.importFile(io);
        S._mediaCache[filePath] = item;
      } catch (eImp) {
        S.report.warnings.push('Khong import duoc Image ' + filePath + ': ' + eImp);
        return null;
      }
    }
    var L = comp.layers.add(item);
    L.name = opts.name || item.name;
    S.report.layers++;
    var iw = item.width || 100;
    var ih = item.height || 100;
    var sc = opts.scale !== undefined ? opts.scale : 100;
    if (opts.w !== undefined && opts.h !== undefined) {
      sc = Math.min(opts.w / iw, opts.h / ih) * 100;
    } else if (opts.w !== undefined) {
      sc = (opts.w / iw) * 100;
    } else if (opts.h !== undefined) {
      sc = (opts.h / ih) * 100;
    }
    S.setT(L, {
      threeD: !!opts.threeD,
      parent: opts.parent || null,
      anchor: [iw / 2, ih / 2],
      pos: opts.pos || [comp.width / 2, comp.height / 2],
      scale: sc,
      rot: opts.rot,
      opacity: opts.opacity,
      inPoint: opts.inPoint,
      outPoint: opts.outPoint
    });
    return L;
  };

  // =========================================================================
  // 9B. V3.0 HELPERS: INTERNAL RESOURCES, HTML ALPHA ASSET & VO TIMELINE SYNC
  // =========================================================================

  S.RESOURCES_DIR = (typeof __SAAS_RESOURCES_DIR__ !== 'undefined' && __SAAS_RESOURCES_DIR__)
    ? String(__SAAS_RESOURCES_DIR__)
    : (function () {
      try { return Folder('~').fsName + '/.claude/skills/effectcraft-saas-motion/resources'; }
      catch (eResDir) { return 'resources'; }
    })();

  // Tra ve duong dan tuyet doi toi tai nguyen noi bo trong skill/resources/
  // category: 'icons' | 'svg' | 'sfx' | 'templates'
  S.resource = function (category, name) {
    var cat = String(category || 'icons');
    var n = String(name || '');
    var hasDot = /\./.test(n);
    if (cat === 'icons' && !hasDot) n = n + '.png';
    else if (cat === 'svg' && !hasDot) n = n + '.svg';
    else if (cat === 'sfx' && !hasDot) n = n + '.wav';
    else if (cat === 'templates' && !hasDot) n = n + '.json';
    return S.RESOURCES_DIR + '/' + cat + '/' + n;
  };

  // Nap nhanh 1 trong 16 icon PNG RGBA noi bo (cursor, check, check-circle, cross, arrow-right,
  // sparkle, send, bell, bulb-on, bulb-off, phone, chat, chart-up, clock, lock, shield)
  S.icon = function (comp, iconName, opts) {
    opts = opts || {};
    var p = S.resource('icons', iconName);
    var copy = {};
    for (var k in opts) {
      if (opts.hasOwnProperty(k)) copy[k] = opts[k];
    }
    if (!copy.name) copy.name = 'Icon_' + String(iconName);
    if (copy.w === undefined && copy.h === undefined && copy.scale === undefined) {
      copy.w = 64;
      copy.h = 64;
    }
    return S.addImage(comp, p, copy);
  };

  // Nhung video HTML/CSS/React/WebGL nen trong suot (.mov ProRes 4444 / .webm alpha tu html_to_alpha.py)
  // Khong chen nen solid chan kenh alpha, tu tat audio cua clip video, ho tro bo goc & 3D tilt.
  S.realUiHtmlAsset = function (comp, alphaVideoPath, opts) {
    opts = opts || {};
    var name = opts.name || 'HtmlAlphaUI';
    var w = opts.w || 1280;
    var h = opts.h || 720;
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var use3D = !!opts.threeD;
    var root = S.nul(comp, name + '_ROOT', {
      pos: use3D ? [pos[0], pos[1], (pos.length >= 3 ? pos[2] : 0)] : [pos[0], pos[1]],
      threeD: use3D,
      parent: opts.parent || null
    });

    var item = S._mediaCache[alphaVideoPath];
    if (!item && alphaVideoPath) {
      try {
        var io = new ImportOptions(new File(alphaVideoPath));
        try { io.importAs = ImportAsType.FOOTAGE; io.sequence = false; } catch (eIo) { }
        item = app.project.importFile(io);
        if (item) S._mediaCache[alphaVideoPath] = item;
      } catch (eImp) {
        S.report.warnings.push('realUiHtmlAsset: loi import "' + alphaVideoPath + '": ' + eImp);
      }
    }

    var mediaL = null;
    if (item) {
      mediaL = comp.layers.add(item);
      mediaL.name = name + '_AlphaVideo';
      S.report.layers++;
      var iw = item.width || w;
      var ih = item.height || h;
      var fit = opts.fit || 'contain';
      var sx = (w / iw) * 100;
      var sy = (h / ih) * 100;
      var sc = (fit === 'cover') ? Math.max(sx, sy) : Math.min(sx, sy);
      S.setT(mediaL, {
        threeD: use3D,
        parent: root,
        anchor: [iw / 2, ih / 2],
        pos: use3D ? [0, 0, 0] : [0, 0],
        scale: use3D ? [sc, sc, 100] : [sc, sc],
        opacity: opts.opacity,
        inPoint: opts.inPoint,
        outPoint: opts.outPoint
      });
      if (opts.startTime !== undefined) mediaL.startTime = opts.startTime;
      if (opts.keepAudio !== true) {
        try { mediaL.audioEnabled = false; } catch (eAud) { }
      }
      if (opts.round && opts.round > 0) {
        var matteL = S.shape(comp, name + '_Matte', [
          { name: 'matte_rect', t: 'rect', size: [w, h], round: opts.round, fill: [255, 255, 255] }
        ], { pos: use3D ? [0, 0, 0] : [0, 0], parent: root, threeD: use3D });
        applyTrackMatte(mediaL, matteL, TrackMatteType.ALPHA);
      }
    } else {
      S.report.warnings.push('realUiHtmlAsset: khong nap duoc "' + (alphaVideoPath || '') + '"');
    }

    if (opts.inSec !== undefined) {
      var t0 = opts.inSec;
      var dur = opts.inDur !== undefined ? opts.inDur : 0.45;
      S.animSec(S.tr(root, 'ADBE Scale'), [[t0, use3D ? [92, 92, 100] : [92, 92]], [t0 + dur, use3D ? [100, 100, 100] : [100, 100], 'BRAND']]);
      if (mediaL) S.animSec(S.tr(mediaL, 'ADBE Opacity'), [[t0, 0], [t0 + dur * 0.65, 100, 'SOFT']]);
    }
    return { root: root, mediaLayer: mediaL };
  };

  // Doc timing tu dong cua 1 canh tu VO_TIMELINE (sinh boi scripts/tts_sync.py)
  S.getSceneTiming = function (timeline, sceneId, fallbackDur) {
    var defDur = (fallbackDur !== undefined) ? fallbackDur : 4.0;
    if (timeline && timeline.by_id && timeline.by_id[sceneId]) {
      return timeline.by_id[sceneId];
    }
    if (timeline && timeline.scenes && timeline.scenes.length) {
      for (var i = 0; i < timeline.scenes.length; i++) {
        if (timeline.scenes[i] && timeline.scenes[i].id === sceneId) {
          return timeline.scenes[i];
        }
      }
    }
    return {
      id: sceneId,
      start: 0,
      duration: defDur,
      end: defDur,
      audio_start: 0,
      audio_duration: 0,
      audio_path: null
    };
  };

  // Tu dong dat toan bo file VO cua cac canh tu VO_TIMELINE len masterComp dung moc audio_start
  S.placeVoTrack = function (masterComp, timeline, opts) {
    opts = opts || {};
    var gainDb = (opts.gainDb !== undefined) ? opts.gainDb : -12;
    var placed = [];
    if (!timeline || !timeline.scenes || !timeline.scenes.length) return placed;
    for (var i = 0; i < timeline.scenes.length; i++) {
      var sc = timeline.scenes[i];
      var ap = sc ? (sc.audio_path || sc.path || sc.file) : null;
      if (!ap) continue;
      var tAud = (sc.audio_start !== undefined) ? sc.audio_start : (sc.start || 0);
      var L = S.addSfx(masterComp, ap, tAud, gainDb);
      if (L) {
        L.name = 'VO_' + (sc.id || (i + 1));
        placed.push({ id: sc.id, layer: L, start: tAud, duration: sc.audio_duration || 0 });
      }
    }
    return placed;
  };

  // =========================================================================
  // 9C. V4.0 CINEMA MOTION ENGINE (BAKED PHYSICS, 3D RIG, WASM FX, TRANSITIONS)
  // =========================================================================

  // --- Private ES3 helpers cho v4.0 ---
  function valLerp(fromVal, toVal, k) {
    if (fromVal instanceof Array || toVal instanceof Array) {
      var a = (fromVal instanceof Array) ? fromVal : [fromVal];
      var b = (toVal instanceof Array) ? toVal : [toVal];
      var len = Math.max(a.length, b.length);
      var out = [];
      for (var d = 0; d < len; d++) {
        var av = (d < a.length && a[d] !== undefined) ? a[d] : 0;
        var bv = (d < b.length && b[d] !== undefined) ? b[d] : 0;
        out.push(av + (bv - av) * k);
      }
      return out;
    }
    return fromVal + (toVal - fromVal) * k;
  }

  function cloneVal(v) {
    if (v instanceof Array) {
      var out = [];
      for (var i = 0; i < v.length; i++) out.push(v[i]);
      return out;
    }
    return v;
  }

  function setFxPropSafe(fx, idxOrName, val) {
    if (!fx) return null;
    try {
      var p = fx.property(idxOrName);
      if (p) p.setValue(val);
      return p;
    } catch (e) {
      return null;
    }
  }

  function getFxPropSafe(fx, namesOrIndices) {
    if (!fx) return null;
    for (var i = 0; i < namesOrIndices.length; i++) {
      try {
        var p = fx.property(namesOrIndices[i]);
        if (p) return p;
      } catch (e) { }
    }
    return null;
  }

  // -------------------------------------------------------------------------
  // 9C.1 BAKED-PHYSICS PURE KEYFRAMES (0 EXPRESSIONS — CHINH TAY TRONG GRAPH EDITOR)
  // -------------------------------------------------------------------------

  // Sinh 4 pure Bezier keys: from -> to + overshoot(10%) -> to - undershoot(2.5%) -> to
  // Ho tro Scalar, Vec2, Vec3; bao dam khoang cach >= 2 frames giua moi key.
  S.overshootBake = function (prop, tStart, durSec, fromVal, toVal, opts) {
    opts = opts || {};
    var dur = (durSec !== undefined && durSec !== null && durSec > 0) ? durSec : 0.55;
    var over = (opts.overshoot !== undefined) ? opts.overshoot : 0.10;
    var under = (opts.undershoot !== undefined) ? opts.undershoot : 0.025;
    var minGap = (opts.minFrameGap !== undefined) ? opts.minFrameGap : 2;
    var inEase = opts.inEase || 'EXPO_OUT';
    var settleEase = opts.settleEase || 'SILK_IO';

    var f0 = S.f(tStart || 0);
    var totalF = Math.max(minGap * 3, S.f(dur));
    var f1 = f0 + Math.round(totalF * 0.44);
    if (f1 < f0 + minGap) f1 = f0 + minGap;
    var f2 = f0 + Math.round(totalF * 0.74);
    if (f2 < f1 + minGap) f2 = f1 + minGap;
    var f3 = f0 + totalF;
    if (f3 < f2 + minGap) f3 = f2 + minGap;

    var v0 = cloneVal(fromVal);
    var v1 = valLerp(fromVal, toVal, 1 + over);
    var v2 = valLerp(fromVal, toVal, 1 - under);
    var v3 = cloneVal(toVal);

    return S.anim(prop, [
      [f0, v0],
      [f1, v1, inEase],
      [f2, v2, settleEase],
      [f3, v3, settleEase]
    ], opts);
  };

  // Giai damped harmonic oscillator thanh 4-5 pure Bezier cuc tri (0 expression)
  // profile: 'UI_CRISP' | 'PLAYFUL_POP' | 'HEAVY_DEVICE'
  S.SPRING_PROFILES = {
    UI_CRISP: { stiffness: 320, damping: 22, mass: 1.0, maxExtrema: 3 },
    PLAYFUL_POP: { stiffness: 260, damping: 14, mass: 1.0, maxExtrema: 4 },
    HEAVY_DEVICE: { stiffness: 150, damping: 15, mass: 1.4, maxExtrema: 3 }
  };

  S.springBake = function (prop, tStart, fromVal, toVal, opts) {
    opts = opts || {};
    var profName = opts.profile || 'UI_CRISP';
    var prof = S.SPRING_PROFILES[profName] || S.SPRING_PROFILES.UI_CRISP;
    var stiffness = (opts.stiffness !== undefined) ? opts.stiffness : prof.stiffness;
    var damping = (opts.damping !== undefined) ? opts.damping : prof.damping;
    var mass = (opts.mass !== undefined) ? opts.mass : prof.mass;
    var maxExtrema = (opts.maxExtrema !== undefined) ? opts.maxExtrema : prof.maxExtrema;
    var minGap = (opts.minFrameGap !== undefined) ? opts.minFrameGap : 2;
    var threshold = (opts.threshold !== undefined) ? opts.threshold : 0.004;

    var wn = Math.sqrt(Math.max(1, stiffness) / Math.max(0.05, mass));
    var zeta = damping / (2 * Math.sqrt(Math.max(1, stiffness) * Math.max(0.05, mass)));
    if (zeta >= 0.96) zeta = 0.72;
    if (zeta < 0.08) zeta = 0.08;
    var sq = Math.sqrt(1 - zeta * zeta);
    var wd = wn * sq;

    var f0 = S.f(tStart || 0);
    var keys = [[f0, cloneVal(fromVal)]];
    var prevF = f0;
    var decayPerHalf = Math.exp(-Math.PI * zeta / sq);
    var amp = decayPerHalf;
    var k;

    for (k = 1; k < maxExtrema; k++) {
      if (amp < threshold) break;
      var tk = (k * Math.PI) / wd;
      var fk = f0 + S.f(tk);
      if (fk < prevF + minGap) fk = prevF + minGap;
      var sign = (k % 2 === 1) ? 1 : -1;
      var normVal = 1 + sign * amp;
      var easeName = (k === 1) ? (opts.inEase || 'EXPO_OUT') : (opts.settleEase || 'SILK_IO');
      keys.push([fk, valLerp(fromVal, toVal, normVal), easeName]);
      prevF = fk;
      amp = amp * decayPerHalf;
    }

    // Key cuoi khoa cung ve dich chinh xac toVal
    var tFinal = (keys.length * Math.PI) / wd;
    var fFinal = f0 + S.f(tFinal);
    if (fFinal < prevF + minGap) fFinal = prevF + minGap;
    keys.push([fFinal, cloneVal(toVal), opts.settleEase || 'SILK_IO']);

    return S.anim(prop, keys, opts);
  };

  // Bake 5-7 pure Bezier keys lac tat dan ADBE Rotate Z + tuy chon rung ADBE Position
  S.shakeBake = function (layer, tStart, opts) {
    opts = opts || {};
    if (!layer) return null;
    var minGap = (opts.minFrameGap !== undefined) ? opts.minFrameGap : 2;
    var pattern = opts.rotPattern || [-4.5, 3.6, -2.4, 1.4, -0.5, 0];
    var ampScale = (opts.amp !== undefined) ? opts.amp : 1.0;
    if (opts.deg !== undefined) ampScale = opts.deg / 4.5;

    var stepSec;
    if (opts.stepSec !== undefined) {
      stepSec = opts.stepSec;
    } else if (opts.dur !== undefined) {
      stepSec = opts.dur / pattern.length;
    } else {
      stepSec = 0.045;
    }

    var rotProp = S.tr(layer, 'ADBE Rotate Z');
    var baseRot = (opts.baseRot !== undefined) ? opts.baseRot : 0;
    if (opts.baseRot === undefined) {
      try {
        var curR = rotProp.value;
        if (typeof curR === 'number' && isFinite(curR)) baseRot = curR;
      } catch (eR) { }
    }

    var f0 = S.f(tStart || 0);
    var rotKeys = [[f0, baseRot]];
    var frameList = [f0];
    var prevF = f0;
    var i;
    for (i = 0; i < pattern.length; i++) {
      var fi = f0 + S.f(stepSec * (i + 1));
      if (fi < prevF + minGap) fi = prevF + minGap;
      var degVal = (i === pattern.length - 1) ? baseRot : (baseRot + pattern[i] * ampScale);
      var easeK = (i === 0) ? (opts.hitEase || 'SPRING_SNAP') : (opts.settleEase || 'SILK_IO');
      rotKeys.push([fi, degVal, easeK]);
      frameList.push(fi);
      prevF = fi;
    }
    S.anim(rotProp, rotKeys, opts);

    // Tuy chon rung ADBE Position tat dan cho impact/click
    var posProp = null;
    var posAmp = (opts.posAmp !== undefined) ? opts.posAmp : opts.posShake;
    if (posAmp) {
      posProp = S.tr(layer, 'ADBE Position');
      var basePos = opts.basePos;
      if (!basePos) {
        try { basePos = cloneVal(posProp.value); } catch (eP) { basePos = [0, 0]; }
      } else {
        basePos = cloneVal(basePos);
      }
      var is3D = !!layer.threeDLayer || (basePos instanceof Array && basePos.length >= 3);
      var ax = (posAmp instanceof Array) ? (posAmp[0] || 0) : Number(posAmp);
      var ay = (posAmp instanceof Array) ? (posAmp[1] !== undefined ? posAmp[1] : ax * 0.5) : (ax * 0.5);
      var az = (posAmp instanceof Array && posAmp.length >= 3) ? posAmp[2] : 0;
      var posKeys = [[frameList[0], cloneVal(basePos)]];
      for (i = 0; i < pattern.length; i++) {
        var ratio = pattern[i] / -4.5;
        var pVal;
        if (i === pattern.length - 1) {
          pVal = cloneVal(basePos);
        } else if (is3D) {
          pVal = [
            basePos[0] + ax * ratio,
            basePos[1] - ay * ratio,
            (basePos[2] !== undefined ? basePos[2] : 0) + az * ratio
          ];
        } else {
          pVal = [basePos[0] + ax * ratio, basePos[1] - ay * ratio];
        }
        var pEase = (i === 0) ? (opts.hitEase || 'SPRING_SNAP') : (opts.settleEase || 'SILK_IO');
        posKeys.push([frameList[i + 1], pVal, pEase]);
      }
      S.anim(posProp, posKeys, opts);
    }

    return { layer: layer, rotProp: rotProp, posProp: posProp, endSec: S.t(prevF) };
  };

  // Anticipation keo lui (108% / nguoc huong 8%) trong 35% dau roi hut vot sang dich trong 65% sau
  S.suckInBake = function (prop, tStart, durSec, fromVal, toVal, opts) {
    opts = opts || {};
    var dur = (durSec !== undefined && durSec !== null && durSec > 0) ? durSec : 0.42;
    var pullBack = (opts.pullBack !== undefined) ? opts.pullBack : 0.08;
    var split = (opts.split !== undefined) ? opts.split : 0.35;
    var minGap = (opts.minFrameGap !== undefined) ? opts.minFrameGap : 2;

    var f0 = S.f(tStart || 0);
    var totalF = Math.max(minGap * 2, S.f(dur));
    var fMid = f0 + Math.round(totalF * split);
    if (fMid < f0 + minGap) fMid = f0 + minGap;
    var fEnd = f0 + totalF;
    if (fEnd < fMid + minGap) fEnd = fMid + minGap;

    var v0 = cloneVal(fromVal);
    var vMid = (opts.anticipationVal !== undefined)
      ? cloneVal(opts.anticipationVal)
      : valLerp(fromVal, toVal, -pullBack);
    var vEnd = cloneVal(toVal);

    return S.anim(prop, [
      [f0, v0],
      [fMid, vMid, opts.pullEase || 'SILK_IO'],
      [fEnd, vEnd, opts.suckEase || 'EXIT_FAST']
    ], opts);
  };

  // -------------------------------------------------------------------------
  // 9C.2 4-TIER 3D CAMERA RIG & 3D TILTED HERO CARD
  // -------------------------------------------------------------------------

  // 4 tang Null (parent TRUOC pos!):
  // Cam_Master_Pos ([cx, cy, 0]) -> Cam_Orbit_Rot ([0,0,0]) -> Cam_Micro_Drift ([0,0,0]) -> Camera_Main
  S.cameraRig3D = function (comp, opts) {
    opts = opts || {};
    var cx = comp.width / 2;
    var cy = comp.height / 2;
    var prefix = opts.prefix || 'Cam';
    var focalMm = (opts.focalMm !== undefined) ? opts.focalMm : 50;
    var zoom = (opts.zoom !== undefined) ? opts.zoom : Math.round(((focalMm / 36) * comp.width) * 100) / 100;

    // 1. Tang 1: Cam_Master_Pos
    var masterPos = S.nul(comp, opts.masterName || (prefix + '_Master_Pos'), {
      threeD: true,
      pos: opts.masterPos || [cx, cy, 0]
    });

    // 2. Tang 2: Cam_Orbit_Rot (parent TRUOC pos)
    var orbitRot = S.nul(comp, opts.orbitName || (prefix + '_Orbit_Rot'), {
      threeD: true,
      parent: masterPos,
      pos: [0, 0, 0]
    });

    // 3. Tang 3: Cam_Micro_Drift (parent TRUOC pos)
    var microDrift = S.nul(comp, opts.driftName || (prefix + '_Micro_Drift'), {
      threeD: true,
      parent: orbitRot,
      pos: [0, 0, 0]
    });

    // 4. Tang 4: Camera_Main (parent TRUOC pos)
    var cam = comp.layers.addCamera(opts.name || 'Camera_Main', [cx, cy]);
    S.report.layers++;
    cam.parent = microDrift;
    try {
      S.tr(cam, 'ADBE Anchor Point').setValue([0, 0, 0]);
    } catch (ePoi) { }
    try {
      S.tr(cam, 'ADBE Position').setValue(opts.camLocalPos || [0, 0, -zoom]);
    } catch (eCpos) { }

    // Camera Options + Real DOF (khoa net tai Z = 0 voi Focus Distance = zoom)
    var camOpts = null;
    try { camOpts = cam.property('ADBE Camera Options Group'); } catch (eCo) { }
    if (camOpts) {
      try { camOpts.property('ADBE Camera Zoom').setValue(zoom); } catch (eZ) { }
      if (opts.dof !== false && S.QUALITY !== 'draft') {
        var focusDist = (opts.focusDistance !== undefined) ? opts.focusDistance : zoom;
        var aperture = (opts.aperture !== undefined) ? opts.aperture : 55;
        var blurLevel = (opts.blurLevel !== undefined) ? opts.blurLevel : 100;
        try { camOpts.property('ADBE Camera Depth of Field').setValue(1); } catch (eDof) { }
        try { camOpts.property('ADBE Camera Focus Distance').setValue(focusDist); } catch (eFd) { }
        try { camOpts.property('ADBE Camera Aperture').setValue(aperture); } catch (eAp) { }
        try { camOpts.property('ADBE Camera Blur Level').setValue(blurLevel); } catch (eBl) { }
        if (opts.focusKeys && opts.focusKeys.length > 0) {
          try {
            S.animSec(camOpts.property('ADBE Camera Focus Distance'), opts.focusKeys);
          } catch (eFk) {
            S.report.warnings.push('cameraRig3D focusKeys: ' + eFk);
          }
        }
      } else {
        try { camOpts.property('ADBE Camera Depth of Field').setValue(0); } catch (eDof0) { }
      }
    }

    // Motion keyframes tren Master_Pos va Orbit_Rot
    if (opts.posKeys && opts.posKeys.length > 0) {
      S.animSec(S.tr(masterPos, 'ADBE Position'), opts.posKeys);
    }
    var ox = opts.orbitXKeys || opts.rotXKeys;
    var oy = opts.orbitYKeys || opts.rotYKeys;
    var oz = opts.orbitZKeys || opts.rotZKeys;
    if (ox && ox.length > 0) S.animSec(S.tr(orbitRot, 'ADBE Rotate X'), ox);
    if (oy && oy.length > 0) S.animSec(S.tr(orbitRot, 'ADBE Rotate Y'), oy);
    if (oz && oz.length > 0) S.animSec(S.tr(orbitRot, 'ADBE Rotate Z'), oz);

    // Baked Micro Drift: 4 pure keyframes CAMERA_GLIDE tren Cam_Micro_Drift (0 expressions!)
    if (opts.drift) {
      var dr = (typeof opts.drift === 'object') ? opts.drift : {};
      var t0 = (dr.tStart !== undefined) ? dr.tStart : 0;
      var tEnd = (dr.tEnd !== undefined) ? dr.tEnd : comp.duration;
      var span = Math.max(0.6, tEnd - t0);
      var ax = (dr.ampX !== undefined) ? dr.ampX : 14;
      var ay = (dr.ampY !== undefined) ? dr.ampY : 8;
      var az = (dr.ampZ !== undefined) ? dr.ampZ : 18;
      var rotAmp = (dr.rotAmp !== undefined) ? dr.rotAmp : 0.6;
      var t1 = t0 + span * 0.33;
      var t2 = t0 + span * 0.67;

      S.animSec(S.tr(microDrift, 'ADBE Position'), [
        [t0, [0, 0, 0]],
        [t1, [ax, -ay, -az], 'CAMERA_GLIDE'],
        [t2, [-ax * 0.85, ay * 0.9, az * 0.65], 'CAMERA_GLIDE'],
        [t0 + span, [0, 0, 0], 'CAMERA_GLIDE']
      ]);
      if (rotAmp !== 0) {
        S.animSec(S.tr(microDrift, 'ADBE Rotate Z'), [
          [t0, 0],
          [t1, rotAmp, 'CAMERA_GLIDE'],
          [t2, -rotAmp * 0.75, 'CAMERA_GLIDE'],
          [t0 + span, 0, 'CAMERA_GLIDE']
        ]);
      }
    }

    return {
      camera: cam,
      masterPos: masterPos,
      orbitRot: orbitRot,
      microDrift: microDrift,
      zoom: zoom,
      focalMm: focalMm
    };
  };

  // Dat anh/video/precomp vao khong gian 3D voi Alpha Matte bo goc, vien specular 1.5px,
  // soft shadow, motionBlur, tuy chon addDeepGlow('subtle_ui') va overshootBake vao canh!
  S.tiltedHeroCard = function (comp, mediaPathOrComp, opts) {
    opts = opts || {};
    var name = opts.name || 'TiltedHeroCard';
    var w = opts.w || 1180;
    var h = opts.h || 680;
    var round = (opts.round !== undefined) ? opts.round : 22;
    var basePos = opts.pos || [comp.width / 2, comp.height / 2];
    var z = (opts.z !== undefined) ? opts.z : ((basePos.length >= 3 && basePos[2] !== undefined) ? basePos[2] : 0);
    var rootPos = [basePos[0], basePos[1], z];
    var rotX = (opts.rotX !== undefined) ? opts.rotX : ((opts.tiltX !== undefined) ? opts.tiltX : 6);
    var rotY = (opts.rotY !== undefined) ? opts.rotY : ((opts.tiltY !== undefined) ? opts.tiltY : -12);
    var rotZ = (opts.rotZ !== undefined) ? opts.rotZ : 0;
    var fit = opts.fit || 'cover';
    var useMb = (opts.motionBlur !== false && S.QUALITY !== 'draft');

    // 1. Resolve sourceItem (CompItem/FootageItem truc tiep hoac import tu duong dan)
    var sourceItem = null;
    var isPlaceholder = false;
    if (!mediaPathOrComp) {
      isPlaceholder = true;
    } else if (typeof mediaPathOrComp === 'object') {
      sourceItem = mediaPathOrComp;
    } else {
      var mPath = String(mediaPathOrComp);
      sourceItem = S._mediaCache[mPath];
      if (!sourceItem) {
        try {
          var io = new ImportOptions(new File(mPath));
          try {
            io.importAs = ImportAsType.FOOTAGE;
            io.sequence = false;
          } catch (eIo) { }
          sourceItem = app.project.importFile(io);
          if (sourceItem) {
            S._mediaCache[mPath] = sourceItem;
          } else {
            S.report.warnings.push('tiltedHeroCard: importFile tra ve null cho "' + mPath + '"');
            isPlaceholder = true;
          }
        } catch (eImp) {
          S.report.warnings.push('tiltedHeroCard: loi import "' + mPath + '": ' + eImp);
          isPlaceholder = true;
        }
      }
    }

    // 2. Root 3D Null (parent TRUOC pos)
    var root = S.nul(comp, name + '_ROOT', {
      threeD: true,
      parent: opts.parent || null,
      pos: rootPos,
      rotX: rotX,
      rotY: rotY,
      rotZ: rotZ,
      motionBlur: useMb
    });

    // 3. Soft Shadow nen
    var shadowBg = S.shape(comp, name + '_ShadowBg', [
      {
        name: 'shadow_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: opts.fill || 'surface'
      }
    ], {
      threeD: true,
      parent: root,
      pos: [0, 0, 0],
      motionBlur: useMb
    });
    if (opts.shadow !== false) {
      applyDropShadow(shadowBg, {
        shadowOp: opts.shadowOp !== undefined ? opts.shadowOp : 115,
        shadowDir: opts.shadowDir !== undefined ? opts.shadowDir : 180,
        shadowDist: opts.shadowDist !== undefined ? opts.shadowDist : 28,
        shadowBlur: opts.shadowBlur !== undefined ? opts.shadowBlur : 60
      });
    }

    // 4. Media / Precomp layer
    var mediaL;
    if (!isPlaceholder && sourceItem) {
      mediaL = comp.layers.add(sourceItem);
      mediaL.name = name + '_Media';
      S.report.layers++;
      var sw = sourceItem.width || w;
      var sh = sourceItem.height || h;
      var sx = (w / sw) * 100;
      var sy = (h / sh) * 100;
      var sc = (fit === 'contain') ? Math.min(sx, sy) : Math.max(sx, sy);
      S.setT(mediaL, {
        threeD: true,
        parent: root,
        anchor: [sw / 2, sh / 2],
        pos: [0, 0, 0],
        scale: [sc, sc, 100],
        motionBlur: useMb
      });
      if (opts.mediaStart !== undefined) mediaL.startTime = opts.mediaStart;
    } else {
      mediaL = S.roundedCard(comp, {
        name: name + '_Placeholder',
        pos: [0, 0, 0],
        w: w,
        h: h,
        round: round,
        fill: opts.fill || 'surface2',
        stroke: false,
        animType: 'none',
        parent: root
      });
      mediaL.threeDLayer = true;
      if (useMb) {
        try { mediaL.motionBlur = true; } catch (eMbP) { }
      }
    }

    // 5. Alpha Matte bo goc
    var matteL = S.shape(comp, name + '_Matte', [
      {
        name: 'matte_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        fill: [255, 255, 255]
      }
    ], {
      threeD: true,
      parent: root,
      pos: [0, 0, 0],
      motionBlur: useMb
    });
    applyTrackMatte(mediaL, matteL, TrackMatteType.ALPHA);

    // 6. Vien specular sang 1.5px
    var borderL = S.shape(comp, name + '_SpecularBorder', [
      {
        name: 'specular_rect',
        t: 'rect',
        size: [w, h],
        round: round,
        stroke: opts.specularColor || [255, 255, 255],
        sw: (opts.specularWidth !== undefined) ? opts.specularWidth : 1.5,
        strokeOp: (opts.specularOp !== undefined) ? opts.specularOp : 42
      }
    ], {
      threeD: true,
      parent: root,
      pos: [0, 0, 0],
      motionBlur: useMb
    });

    // 7. Tuy chon gan DeepGlow nhe ('subtle_ui')
    var glowFx = null;
    if (opts.deepGlow) {
      var dgOpts = (typeof opts.deepGlow === 'object') ? opts.deepGlow : { preset: 'subtle_ui' };
      glowFx = S.addDeepGlow(borderL, dgOpts);
    }

    // 8. Tuy chon overshootBake vao canh
    if (opts.inSec !== undefined && opts.animateIn !== false) {
      var t0 = opts.inSec;
      var inDur = (opts.inDur !== undefined) ? opts.inDur : 0.65;
      var offX = (opts.enterOffsetX !== undefined) ? opts.enterOffsetX : 0;
      var offY = (opts.enterOffsetY !== undefined) ? opts.enterOffsetY : 88;
      var offZ = (opts.enterOffsetZ !== undefined) ? opts.enterOffsetZ : 140;
      var fromPos = [rootPos[0] + offX, rootPos[1] + offY, rootPos[2] + offZ];
      var fromSc = (opts.enterScale !== undefined) ? opts.enterScale : [88, 88, 88];
      S.overshootBake(S.tr(root, 'ADBE Position'), t0, inDur, fromPos, rootPos, {
        overshoot: (opts.overshoot !== undefined) ? opts.overshoot : 0.08,
        undershoot: (opts.undershoot !== undefined) ? opts.undershoot : 0.02
      });
      S.overshootBake(S.tr(root, 'ADBE Scale'), t0, inDur, fromSc, [100, 100, 100], {
        overshoot: 0.06,
        undershoot: 0.015
      });
      if (opts.enterRotY !== undefined) {
        S.overshootBake(S.tr(root, 'ADBE Rotate Y'), t0, inDur, opts.enterRotY, rotY, {
          overshoot: 0.08,
          undershoot: 0.02
        });
      }
      var fadeKeys = [[t0, 0], [t0 + inDur * 0.45, 100, 'SOFT']];
      S.animSec(S.tr(shadowBg, 'ADBE Opacity'), fadeKeys);
      S.animSec(S.tr(mediaL, 'ADBE Opacity'), fadeKeys);
      S.animSec(S.tr(borderL, 'ADBE Opacity'), fadeKeys);
    }

    if (opts.inPoint !== undefined || opts.outPoint !== undefined) {
      var allL = [root, shadowBg, mediaL, matteL, borderL];
      for (var li = 0; li < allL.length; li++) {
        if (opts.inPoint !== undefined) allL[li].inPoint = opts.inPoint;
        if (opts.outPoint !== undefined) allL[li].outPoint = opts.outPoint;
      }
    }

    return {
      root: root,
      shadowBg: shadowBg,
      media: mediaL,
      matte: matteL,
      border: borderL,
      glowFx: glowFx,
      width: w,
      height: h
    };
  };

  // -------------------------------------------------------------------------
  // 9C.3 4 VERIFIED WASM PLUGIN WRAPPERS (EFFECTCRAFT 0.17.0 MATCHNAMES)
  // -------------------------------------------------------------------------

  S.DEEP_GLOW_PRESETS = {
    subtle_ui: { threshold: 0.72, radius: 18, exposure: 0.42, tintStrength: 0.35, unmult: 0 },
    hero_bloom: { threshold: 0.55, radius: 34, exposure: 0.75, tintStrength: 0.45, unmult: 0 },
    neon_energy: { threshold: 0.35, radius: 48, exposure: 1.15, tintStrength: 0.75, unmult: 0 }
  };

  // matchName: 'plugineverything.deepglow'
  // params: 1:Threshold, 2:Radius, 3:Exposure, 6:Glow Tint, 7:Tint Strength, 8:Unmult
  S.addDeepGlow = function (layer, opts) {
    opts = opts || {};
    if (!layer || S.QUALITY === 'draft') return null;
    var presetName = opts.preset || 'subtle_ui';
    var pre = S.DEEP_GLOW_PRESETS[presetName] || S.DEEP_GLOW_PRESETS.subtle_ui;
    try {
      var fx = layer.property('ADBE Effect Parade').addProperty('plugineverything.deepglow');
      if (opts.name) fx.name = opts.name;
      setFxPropSafe(fx, 1, (opts.threshold !== undefined) ? opts.threshold : pre.threshold);
      setFxPropSafe(fx, 2, (opts.radius !== undefined) ? opts.radius : pre.radius);
      setFxPropSafe(fx, 3, (opts.exposure !== undefined) ? opts.exposure : pre.exposure);
      if (opts.tint || opts.color) {
        setFxPropSafe(fx, 6, S.rgb(opts.tint || opts.color));
        setFxPropSafe(fx, 7, (opts.tintStrength !== undefined) ? opts.tintStrength : pre.tintStrength);
      } else if (opts.tintStrength !== undefined) {
        setFxPropSafe(fx, 7, opts.tintStrength);
      }
      setFxPropSafe(fx, 8, (opts.unmult !== undefined) ? (opts.unmult ? 1 : 0) : pre.unmult);
      S.report.wasmEffects.push({
        matchName: 'plugineverything.deepglow',
        layer: layer.name,
        preset: presetName
      });
      return fx;
    } catch (eDg) {
      S.report.warnings.push('addDeepGlow tren ' + layer.name + ': ' + eDg);
      return null;
    }
  };

  // matchName: 'videocopilot.opticalflares' tren Solid den
  // params: 1:Source XY, 2:Lens Color, 3:Brightness, 4:Scale, 5:Anamorphic Streak, 6:On Transparent
  S.addOpticalFlare = function (comp, opts) {
    opts = opts || {};
    if (!comp || S.QUALITY === 'draft') return null;
    var L = comp.layers.addSolid([0, 0, 0], opts.name || 'OpticalFlare', comp.width, comp.height, 1, comp.duration);
    S.report.layers++;
    if (opts.parent) L.parent = opts.parent;
    if (opts.inPoint !== undefined) L.inPoint = Math.max(0, opts.inPoint);
    if (opts.outPoint !== undefined) L.outPoint = Math.min(comp.duration, opts.outPoint);
    if (opts.opacity !== undefined) S.tr(L, 'ADBE Opacity').setValue(opts.opacity);
    var onTrans = (opts.onTransparent === true);
    if (!onTrans) {
      try { L.blendingMode = opts.blendingMode || BlendingMode.ADD; } catch (eBm) { }
    } else if (opts.blendingMode) {
      try { L.blendingMode = opts.blendingMode; } catch (eBm2) { }
    }

    try {
      var fx = L.property('ADBE Effect Parade').addProperty('videocopilot.opticalflares');
      var srcPos = opts.pos || [comp.width * 0.5, comp.height * 0.5];
      setFxPropSafe(fx, 1, srcPos);
      setFxPropSafe(fx, 2, S.rgb(opts.color || 'primary'));
      setFxPropSafe(fx, 3, (opts.brightness !== undefined) ? opts.brightness : 35);
      setFxPropSafe(fx, 4, (opts.scale !== undefined) ? opts.scale : 100);
      setFxPropSafe(fx, 5, (opts.streak !== undefined) ? opts.streak : ((opts.anamorphic !== undefined) ? opts.anamorphic : 65));
      setFxPropSafe(fx, 6, onTrans ? 1 : 0);

      if (opts.posKeys && opts.posKeys.length > 0) {
        var p1 = getFxPropSafe(fx, [1]);
        if (p1) S.animSec(p1, opts.posKeys);
      }
      if (opts.brightnessKeys && opts.brightnessKeys.length > 0) {
        var p3 = getFxPropSafe(fx, [3]);
        if (p3) S.animSec(p3, opts.brightnessKeys);
      }
      if (opts.opacityKeys && opts.opacityKeys.length > 0) {
        S.animSec(S.tr(L, 'ADBE Opacity'), opts.opacityKeys);
      }
      S.report.wasmEffects.push({
        matchName: 'videocopilot.opticalflares',
        layer: L.name,
        comp: comp.name
      });
      return { layer: L, effect: fx };
    } catch (eOf) {
      S.report.warnings.push('addOpticalFlare tren ' + L.name + ': ' + eOf);
      return { layer: L, effect: null };
    }
  };

  // matchName: 'videocopilot.saber' tren Solid den (2-point beam)
  // params: 1:Core Start, 2:Core End, 3:Glow Color, 4:Core Size, 5:Glow Intensity,
  //         6:Glow Spread, 7:Start Size, 8:End Size, 10:Composite on Transparent = 1
  S.addSaberBeam = function (comp, opts) {
    opts = opts || {};
    if (!comp || S.QUALITY === 'draft') return null;
    var L = comp.layers.addSolid([0, 0, 0], opts.name || 'SaberBeam', comp.width, comp.height, 1, comp.duration);
    S.report.layers++;
    if (opts.parent) L.parent = opts.parent;
    if (opts.inPoint !== undefined) L.inPoint = Math.max(0, opts.inPoint);
    if (opts.outPoint !== undefined) L.outPoint = Math.min(comp.duration, opts.outPoint);
    if (opts.opacity !== undefined) S.tr(L, 'ADBE Opacity').setValue(opts.opacity);
    if (opts.blendingMode) {
      try { L.blendingMode = opts.blendingMode; } catch (eBm) { }
    } else if (opts.onTransparent === false) {
      try { L.blendingMode = BlendingMode.ADD; } catch (eBm2) { }
    }

    try {
      var fx = L.property('ADBE Effect Parade').addProperty('videocopilot.saber');
      var pStart = opts.start || [comp.width * 0.2, comp.height * 0.5];
      var pEnd = opts.end || [comp.width * 0.8, comp.height * 0.5];
      setFxPropSafe(fx, 1, pStart);
      setFxPropSafe(fx, 2, pEnd);
      setFxPropSafe(fx, 3, S.rgb(opts.color || 'primary'));
      setFxPropSafe(fx, 4, (opts.coreSize !== undefined) ? opts.coreSize : 2.5);
      setFxPropSafe(fx, 5, (opts.glowIntensity !== undefined) ? opts.glowIntensity : 45);
      setFxPropSafe(fx, 6, (opts.glowSpread !== undefined) ? opts.glowSpread : 35);
      setFxPropSafe(fx, 7, (opts.startSize !== undefined) ? opts.startSize : 100);
      setFxPropSafe(fx, 8, (opts.endSize !== undefined) ? opts.endSize : 100);
      setFxPropSafe(fx, 10, (opts.onTransparent !== undefined) ? (opts.onTransparent ? 1 : 0) : 1);

      if (opts.startKeys && opts.startKeys.length > 0) {
        var sp1 = getFxPropSafe(fx, [1]);
        if (sp1) S.animSec(sp1, opts.startKeys);
      }
      if (opts.endKeys && opts.endKeys.length > 0) {
        var sp2 = getFxPropSafe(fx, [2]);
        if (sp2) S.animSec(sp2, opts.endKeys);
      }
      if (opts.intensityKeys && opts.intensityKeys.length > 0) {
        var sp5 = getFxPropSafe(fx, [5]);
        if (sp5) S.animSec(sp5, opts.intensityKeys);
      }
      if (opts.opacityKeys && opts.opacityKeys.length > 0) {
        S.animSec(S.tr(L, 'ADBE Opacity'), opts.opacityKeys);
      }
      S.report.wasmEffects.push({
        matchName: 'videocopilot.saber',
        layer: L.name,
        comp: comp.name
      });
      return { layer: L, effect: fx };
    } catch (eSb) {
      S.report.warnings.push('addSaberBeam tren ' + L.name + ': ' + eSb);
      return { layer: L, effect: null };
    }
  };

  // matchName: 'videocopilot.twitch' — burst ngan 4-8f (1:Glitch Amount 0->32->0, 3:RGB Split)
  S.addTwitchHit = function (layer, tHit, opts) {
    opts = opts || {};
    if (!layer || S.QUALITY === 'draft') return null;
    var frames = (opts.frames !== undefined) ? Math.max(4, Math.min(8, Math.round(opts.frames))) : 6;
    var amount = (opts.amount !== undefined && typeof opts.amount === 'number') ? opts.amount : 32;
    var rgbSplit = 12;
    if (typeof opts.rgbSplit === 'boolean') {
      rgbSplit = opts.rgbSplit ? 12 : 0;
    } else if (typeof opts.rgbSplit === 'number') {
      rgbSplit = opts.rgbSplit;
    }
    var speedVal = (typeof opts.speed === 'number') ? opts.speed : null;

    var fHit = S.f(tHit || 0);
    var halfF = Math.max(2, Math.round(frames / 2));
    var fStart = Math.max(0, fHit - halfF);
    var fPeak = fHit;
    if (fPeak < fStart + 2) fPeak = fStart + 2;
    var fEnd = fPeak + halfF;
    if (fEnd < fPeak + 2) fEnd = fPeak + 2;

    try {
      var fx = layer.property('ADBE Effect Parade').addProperty('videocopilot.twitch');
      if (opts.name) fx.name = opts.name;
      var pAmt = getFxPropSafe(fx, [1]);
      if (pAmt) {
        S.anim(pAmt, [
          [fStart, 0],
          [fPeak, amount, 'SPRING_SNAP'],
          [fEnd, 0, 'EXPO_OUT']
        ]);
      }
      if (speedVal !== null) {
        var pSpd = getFxPropSafe(fx, [2]);
        if (pSpd) pSpd.setValue(speedVal);
      }
      var pRgb = getFxPropSafe(fx, [3]);
      if (pRgb) {
        if (opts.staticRgbSplit) {
          pRgb.setValue(rgbSplit);
        } else {
          S.anim(pRgb, [
            [fStart, 0],
            [fPeak, rgbSplit, 'SPRING_SNAP'],
            [fEnd, 0, 'EXPO_OUT']
          ]);
        }
      }
      S.report.wasmEffects.push({
        matchName: 'videocopilot.twitch',
        layer: layer.name,
        tHit: tHit || 0
      });
      return fx;
    } catch (eTw) {
      S.report.warnings.push('addTwitchHit tren ' + layer.name + ': ' + eTw);
      return null;
    }
  };

  // -------------------------------------------------------------------------
  // 9C.4 ADJUSTMENT LAYER, DYNAMIC TRANSITIONS & MASTER OPTICAL FINISH
  // -------------------------------------------------------------------------

  S.adjustmentLayer = function (comp, name, inSec, outSec) {
    var L = comp.layers.addSolid([1, 1, 1], name || 'AdjustmentLayer', comp.width, comp.height, 1, comp.duration);
    L.adjustmentLayer = true;
    S.report.layers++;
    if (inSec !== undefined && inSec !== null) L.inPoint = Math.max(0, inSec);
    if (outSec !== undefined && outSec !== null) L.outPoint = Math.min(comp.duration, outSec);
    return L;
  };

  // Adjustment Layer bac cau tCut gan 'ec.blur.directional' (1:Direction, 2:Blur Length 0->120->0)
  S.transitionWhipPan = function (comp, tCut, opts) {
    opts = opts || {};
    var dur = (opts.dur !== undefined) ? opts.dur : 0.32;
    var halfDur = dur / 2;
    var inSec = Math.max(0, tCut - halfDur);
    var outSec = Math.min(comp.duration, tCut + halfDur);
    var direction = (opts.direction !== undefined) ? opts.direction : 90;
    var blurLen = (opts.blurLength !== undefined) ? opts.blurLength : 120;

    var L = S.adjustmentLayer(comp, opts.name || 'Trans_WhipPan', inSec, outSec);
    try { L.moveToBeginning(); } catch (eMv) { }

    var fStart = S.f(inSec);
    var fPeak = S.f(tCut);
    if (fPeak < fStart + 2) fPeak = fStart + 2;
    var fEnd = S.f(outSec);
    if (fEnd < fPeak + 2) fEnd = fPeak + 2;

    try {
      var fx = L.property('ADBE Effect Parade').addProperty('ec.blur.directional');
      setFxPropSafe(fx, 1, direction);
      var pLen = getFxPropSafe(fx, [2, 'Blur Length']);
      if (pLen) {
        S.anim(pLen, [
          [fStart, 0],
          [fPeak, blurLen, 'PUSH_WHIP'],
          [fEnd, 0, 'CATCH_WHIP']
        ]);
      }
      return { layer: L, effect: fx };
    } catch (eWp) {
      S.report.warnings.push('transitionWhipPan: ' + eWp);
      return { layer: L, effect: null };
    }
  };

  // Adjustment Layer bac cau tCut gan 'ec.blur.ccradialfast' (Amount 0->80->0)
  S.transitionZoomBurst = function (comp, tCut, opts) {
    opts = opts || {};
    var dur = (opts.dur !== undefined) ? opts.dur : 0.32;
    var halfDur = dur / 2;
    var inSec = Math.max(0, tCut - halfDur);
    var outSec = Math.min(comp.duration, tCut + halfDur);
    var amount = (opts.amount !== undefined) ? opts.amount : 80;

    var L = S.adjustmentLayer(comp, opts.name || 'Trans_ZoomBurst', inSec, outSec);
    try { L.moveToBeginning(); } catch (eMv) { }

    var fStart = S.f(inSec);
    var fPeak = S.f(tCut);
    if (fPeak < fStart + 2) fPeak = fStart + 2;
    var fEnd = S.f(outSec);
    if (fEnd < fPeak + 2) fEnd = fPeak + 2;

    try {
      var fx = L.property('ADBE Effect Parade').addProperty('ec.blur.ccradialfast');
      if (opts.center) {
        var pCtr = getFxPropSafe(fx, ['Center', 1]);
        if (pCtr && pCtr.value instanceof Array) {
          try { pCtr.setValue(opts.center); } catch (eC) { }
        }
      }
      var pAmt = null;
      try { pAmt = fx.property('Amount'); } catch (eA0) { }
      if (!pAmt) {
        var candIdx = [1, 2];
        for (var ci = 0; ci < candIdx.length; ci++) {
          try {
            var cp = fx.property(candIdx[ci]);
            if (cp && !(cp.value instanceof Array)) {
              pAmt = cp;
              break;
            }
          } catch (eCi) { }
        }
      }
      if (pAmt) {
        S.anim(pAmt, [
          [fStart, 0],
          [fPeak, amount, 'PUSH_WHIP'],
          [fEnd, 0, 'CATCH_WHIP']
        ]);
      }
      return { layer: L, effect: fx };
    } catch (eZb) {
      S.report.warnings.push('transitionZoomBurst: ' + eZb);
      return { layer: L, effect: null };
    }
  };

  // Animate dong bo Rect Size + Rect Roundness + Position (khong meo goc bo khi bien hinh!)
  S.containerMorph = function (shapeLayer, groupName, tStart, tEnd, fromSpec, toSpec, opts) {
    opts = opts || {};
    fromSpec = fromSpec || {};
    toSpec = toSpec || {};
    var ease = opts.ease || 'SILK_IO';

    if (fromSpec.size && toSpec.size) {
      S.animSec(S.item(shapeLayer, groupName, 'size'), [
        [tStart, fromSpec.size],
        [tEnd, toSpec.size, ease]
      ], opts);
    }
    if (fromSpec.round !== undefined && toSpec.round !== undefined) {
      S.animSec(S.item(shapeLayer, groupName, 'round'), [
        [tStart, fromSpec.round],
        [tEnd, toSpec.round, ease]
      ], opts);
    }
    if (fromSpec.pos && toSpec.pos) {
      var posProp = opts.layerPos
        ? S.tr(shapeLayer, 'ADBE Position')
        : S.item(shapeLayer, groupName, 'pos');
      S.animSec(posProp, [
        [tStart, fromSpec.pos],
        [tEnd, toSpec.pos, ease]
      ], opts);
    }
    if (fromSpec.op !== undefined && toSpec.op !== undefined) {
      S.animSec(S.item(shapeLayer, groupName, 'op'), [
        [tStart, fromSpec.op],
        [tEnd, toSpec.op, ease]
      ], opts);
    }
    return { layer: shapeLayer, group: groupName, tStart: tStart, tEnd: tEnd };
  };

  // Adjustment Layer tren cung cua MAIN gan 'ec.stylize.ccvignette' + 'ec.noise.addgrain' (fallback 'ec.noise.noise')
  S.masterOpticalFinish = function (comp, opts) {
    opts = opts || {};
    if (!comp || S.QUALITY === 'draft') return null;
    var L = S.adjustmentLayer(comp, opts.name || 'MASTER_OpticalFinish', 0, comp.duration);
    try { L.moveToBeginning(); } catch (eMv) { }

    var vigFx = null;
    if (opts.vignette !== false) {
      try {
        vigFx = L.property('ADBE Effect Parade').addProperty('ec.stylize.ccvignette');
        var vAmt = (opts.vignetteAmount !== undefined) ? opts.vignetteAmount : 22;
        var pVAmt = getFxPropSafe(vigFx, ['Amount', 1]);
        if (pVAmt) pVAmt.setValue(vAmt);
        if (opts.vignetteAngle !== undefined) {
          var pVAng = getFxPropSafe(vigFx, ['Angle of View', 2]);
          if (pVAng) pVAng.setValue(opts.vignetteAngle);
        }
      } catch (eVig) {
        S.report.warnings.push('masterOpticalFinish ccvignette: ' + eVig);
      }
    }

    var grainFx = null;
    if (opts.grain !== false) {
      try {
        grainFx = L.property('ADBE Effect Parade').addProperty('ec.noise.addgrain');
        var gInt = (opts.grainIntensity !== undefined) ? opts.grainIntensity : 0.35;
        var pGInt = getFxPropSafe(grainFx, ['Intensity', 1]);
        if (pGInt) pGInt.setValue(gInt);
      } catch (eGr) {
        try {
          grainFx = L.property('ADBE Effect Parade').addProperty('ec.noise.noise');
          var nAmt = (opts.noiseAmount !== undefined) ? opts.noiseAmount : 2.5;
          var pNAmt = getFxPropSafe(grainFx, ['Amount of Noise', 'Amount', 1]);
          if (pNAmt) pNAmt.setValue(nAmt);
        } catch (eNs) {
          S.report.warnings.push('masterOpticalFinish grain/noise: ' + eNs);
        }
      }
    }

    return { layer: L, vignette: vigFx, grain: grainFx };
  };

  // =========================================================================
  // 10. ES3-SAFE JSON SERIALIZER (VI ES3 KHONG CO JSON.stringify)
  // =========================================================================
  function escapeJsonStr(s) {
    var out = '';
    for (var i = 0; i < s.length; i++) {
      var ch = s.charAt(i);
      if (ch === '\\') out += '\\\\';
      else if (ch === '"') out += '\\"';
      else if (ch === '\n') out += '\\n';
      else if (ch === '\r') out += '\\r';
      else if (ch === '\t') out += '\\t';
      else out += ch;
    }
    return '"' + out + '"';
  }

  S.toJson = function (val) {
    var i, parts;
    if (val === null || val === undefined) return 'null';
    var t = typeof val;
    if (t === 'boolean') return val ? 'true' : 'false';
    if (t === 'number') return isFinite(val) ? String(val) : 'null';
    if (t === 'string') return escapeJsonStr(val);
    if (val instanceof Array) {
      parts = [];
      for (i = 0; i < val.length; i++) parts.push(S.toJson(val[i]));
      return '[' + parts.join(',') + ']';
    }
    if (t === 'object') {
      parts = [];
      for (var k in val) {
        if (val.hasOwnProperty(k) && typeof val[k] !== 'function') {
          parts.push(escapeJsonStr(String(k)) + ':' + S.toJson(val[k]));
        }
      }
      return '{' + parts.join(',') + '}';
    }
    return 'null';
  };
})(SAAS);
