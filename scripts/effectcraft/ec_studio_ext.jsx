// ec_studio_ext.jsx — Studio 2.5D/3D, Halo Glow, Orbit & 60fps Extension (v3.0)
// Mo rong truc tiep doi tuong SAAS tu ec_saas_lib.jsx (100% ES3 tuong thich EffectCraft 0.17+).
// Tai hien 6 phong cach Pinterest (Officely, Ask Kopdes, Dink.ai, InVideo, Matrix, NeuraMade)
// danh rieng cho he sinh thai OPA: OPA Agent Chatbot, OPA CRM, va OPA Business.

(function (S) {
  if (!S) throw new Error('ec_studio_ext.jsx can nap ec_saas_lib.jsx truoc!');

  // =========================================================================
  // 1. 60FPS PRESETS & OPA ECOSYSTEM THEMES
  // =========================================================================
  S.PRESETS['1080p_60'] = { W: 1920, H: 1080, FPS: 60, scale: 1 };
  S.PRESETS['vertical_60'] = { W: 1080, H: 1920, FPS: 60, scale: 1 };
  S.PRESETS['4k_60'] = { W: 3840, H: 2160, FPS: 60, scale: 2 };

  S.THEMES.opa_crm_dark = {
    bg: [9, 13, 22],
    surface: [17, 24, 39],
    surface2: [26, 36, 56],
    border: [45, 62, 94],
    primary: [0, 104, 255],
    accent: [77, 196, 255],
    text: [248, 250, 252],
    muted: [148, 163, 184],
    success: [16, 185, 129],
    danger: [239, 68, 68]
  };

  S.THEMES.opa_crm_light = {
    bg: [244, 247, 253],
    surface: [255, 255, 255],
    surface2: [235, 242, 252],
    border: [214, 226, 243],
    primary: [0, 104, 255],
    accent: [56, 189, 248],
    text: [15, 23, 42],
    muted: [100, 116, 139],
    success: [5, 150, 105],
    danger: [220, 38, 38]
  };

  S.THEMES.opa_chatbot_glow = {
    bg: [6, 13, 26],
    surface: [13, 25, 48],
    surface2: [21, 40, 74],
    border: [42, 78, 138],
    primary: [27, 110, 243],
    accent: [77, 196, 255],
    text: [255, 255, 255],
    muted: [158, 182, 219],
    success: [16, 185, 129],
    danger: [239, 68, 68]
  };

  S.THEMES.kopdes_violet = {
    bg: [14, 7, 28],
    surface: [26, 14, 52],
    surface2: [40, 22, 78],
    border: [86, 52, 158],
    primary: [139, 92, 246],
    accent: [217, 70, 239],
    text: [250, 245, 255],
    muted: [196, 181, 253],
    success: [16, 185, 129],
    danger: [244, 63, 94]
  };

  S.THEMES.opa_cream = {
    bg: [245, 243, 238],
    surface: [255, 255, 255],
    surface2: [235, 230, 221],
    border: [216, 209, 197],
    primary: [27, 110, 243],
    accent: [77, 196, 255],
    text: [11, 31, 77],
    muted: [100, 116, 139],
    success: [16, 185, 129],
    danger: [239, 68, 68]
  };

  // =========================================================================
  // 2. PORTABLE ASSET RESOLVERS & EFFECT HELPERS
  // =========================================================================
  S.skillRoot = function () {
    if (typeof __STUDIO_SKILL_DIR__ !== 'undefined' && __STUDIO_SKILL_DIR__) {
      return String(__STUDIO_SKILL_DIR__);
    }
    return '.';
  };

  S.skillAsset = function (relPath) {
    var base = S.skillRoot();
    if (base.charAt(base.length - 1) === '/') base = base.substring(0, base.length - 1);
    if (relPath.charAt(0) === '/') relPath = relPath.substring(1);
    return base + '/' + relPath;
  };

  S.brandAsset = function (fileName) {
    return S.skillAsset('resources/brand/' + fileName);
  };

  S.uiAsset = function (fileName) {
    return S.skillAsset('resources/ui-captures/' + fileName);
  };

  S.sfxAsset = function (fileName) {
    return S.skillAsset('resources/sfx/' + fileName);
  };

  S.applyGlow = function (layer, opts) {
    opts = opts || {};
    var radius = opts.radius !== undefined ? opts.radius : 65;
    var intensity = opts.intensity !== undefined ? opts.intensity : 0.75;
    try {
      var dg = layer.property('ADBE Effect Parade').addProperty('DeepGlow');
      try { dg.property('Radius').setValue(radius); } catch (e1) { try { dg.property(1).setValue(radius); } catch (e1b) {} }
      try { dg.property('Exposure').setValue(intensity); } catch (e2) { try { dg.property(2).setValue(intensity); } catch (e2b) {} }
      return dg;
    } catch (eDg) {}
    try {
      var gl = layer.property('ADBE Effect Parade').addProperty('ADBE Glo2');
      try { gl.property(2).setValue(radius); } catch (eg1) {}
      try { gl.property(3).setValue(intensity); } catch (eg2) {}
      return gl;
    } catch (eGl) {}
    return null;
  };

  S.applyBlur = function (layer, radius) {
    var r = radius !== undefined ? radius : 48;
    var names = ['ADBE Gaussian Blur 2', 'ADBE Fast Blur', 'ADBE Gaussian Blur'];
    for (var i = 0; i < names.length; i++) {
      try {
        var fx = layer.property('ADBE Effect Parade').addProperty(names[i]);
        fx.property(1).setValue(r);
        return fx;
      } catch (e) {}
    }
    return null;
  };

  // =========================================================================
  // 3. ATMOSPHERE & LIGHTING RIGS (DINK.AI / KOPDES / NEURAMADE / OFFICELY)
  // =========================================================================

  // Vong hao quang phat sang Eclipse Halo Ring (Pin 2 Ask Kopdes & Pin 3 Dink.ai)
  S.haloRing = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'HaloRing';
    var pos = opts.pos || [comp.width / 2, -comp.height * 0.12];
    var radius = opts.radius || Math.round(comp.width * 0.44);
    var color = opts.color || 'primary';
    var accent = opts.accent || 'accent';
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;

    var root = S.nul(comp, name + '_ROOT', { pos: pos });

    // Tang 1: Quang sang mem rong
    var auraOuter = S.shape(comp, name + '_AuraOuter', [
      {
        name: 'outer_ring',
        t: 'ellipse',
        size: [radius * 2, radius * 2],
        stroke: color,
        sw: Math.round(radius * 0.24),
        strokeOp: opts.outerOp !== undefined ? opts.outerOp : 22
      },
      {
        name: 'mid_ring',
        t: 'ellipse',
        size: [radius * 1.96, radius * 1.96],
        stroke: accent,
        sw: Math.round(radius * 0.09),
        strokeOp: opts.midOp !== undefined ? opts.midOp : 38
      }
    ], { pos: [0, 0], parent: root });
    S.applyBlur(auraOuter, opts.blur !== undefined ? opts.blur : 75);
    S.applyGlow(auraOuter, { radius: 90, intensity: 0.65 });

    // Tang 2: Loi sang sac net
    var coreRing = S.shape(comp, name + '_Core', [
      {
        name: 'core_arc',
        t: 'ellipse',
        size: [radius * 1.94, radius * 1.94],
        stroke: accent,
        sw: opts.coreWidth || 6,
        strokeOp: opts.coreOp !== undefined ? opts.coreOp : 78,
        trim: opts.trim || [12, 88]
      }
    ], { pos: [0, 0], rot: opts.rot !== undefined ? opts.rot : 90, parent: root });
    S.applyBlur(coreRing, 8);
    S.applyGlow(coreRing, { radius: 42, intensity: 0.85 });

    S.animSec(S.tr(root, 'ADBE Scale'), [
      [tIn, [90, 90]],
      [Math.min(tOut, tIn + 2.4), [102, 102], 'SOFT'],
      [tOut, [108, 108], 'SOFT']
    ]);
    if (opts.fadeIn !== false) {
      S.animSec(S.tr(auraOuter, 'ADBE Opacity'), [[tIn, 0], [tIn + 0.6, 100, 'SOFT']]);
      S.animSec(S.tr(coreRing, 'ADBE Opacity'), [[tIn, 0], [tIn + 0.6, 100, 'SOFT']]);
    }

    root.inPoint = tIn;
    root.outPoint = tOut;
    auraOuter.inPoint = tIn;
    auraOuter.outPoint = tOut;
    coreRing.inPoint = tIn;
    coreRing.outPoint = tOut;

    return { root: root, auraOuter: auraOuter, coreRing: coreRing };
  };

  // Den chieu dinh Volumetric Spotlight + Luoi kien truc mo (Pin 6 NeuraMade)
  S.spotlightGridBg = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'SpotlightGrid';
    var w = comp.width;
    var h = comp.height;
    var cell = opts.cellSize || 96;
    var gridOp = opts.gridOp !== undefined ? opts.gridOp : 14;
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;

    var gridItems = [];
    var x, y, idx = 0;
    for (x = -w / 2; x <= w / 2; x += cell) {
      idx++;
      gridItems.push({
        name: 'vx_' + idx,
        t: 'path',
        v: [[x, -h / 2], [x, h / 2]],
        closed: false,
        stroke: opts.gridColor || 'border',
        sw: 1,
        strokeOp: gridOp
      });
    }
    for (y = -h / 2; y <= h / 2; y += cell) {
      idx++;
      gridItems.push({
        name: 'hy_' + idx,
        t: 'path',
        v: [[-w / 2, y], [w / 2, y]],
        closed: false,
        stroke: opts.gridColor || 'border',
        sw: 1,
        strokeOp: gridOp
      });
    }
    var gridL = S.shape(comp, name + '_Grid', gridItems, { pos: [w / 2, h / 2] });

    // Luong sang non tu dinh chieu xuong
    var beamL = S.shape(comp, name + '_Beam', [
      {
        name: 'cone_main',
        t: 'path',
        v: [[-180, -h * 0.55], [180, -h * 0.55], [w * 0.42, h * 0.52], [-w * 0.42, h * 0.52]],
        closed: true,
        fill: opts.beamColor || 'primary',
        fillOp: opts.beamOp !== undefined ? opts.beamOp : 20
      },
      {
        name: 'cone_core',
        t: 'path',
        v: [[-70, -h * 0.55], [70, -h * 0.55], [w * 0.20, h * 0.35], [-w * 0.20, h * 0.35]],
        closed: true,
        fill: opts.accentColor || 'accent',
        fillOp: opts.coreOp !== undefined ? opts.coreOp : 18
      }
    ], { pos: [w / 2, h / 2] });
    S.applyBlur(beamL, 95);

    gridL.inPoint = tIn;
    gridL.outPoint = tOut;
    beamL.inPoint = tIn;
    beamL.outPoint = tOut;
    return { grid: gridL, beam: beamL };
  };

  // Nen sang Clean SaaS + vach kinh soc Fluted Glass (Pin 1 Officely)
  S.frostedCleanBg = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'FrostedCleanBg';
    var w = comp.width;
    var h = comp.height;
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;

    var clouds = S.shape(comp, name + '_Clouds', [
      {
        name: 'blob_top_right',
        t: 'ellipse',
        size: [w * 0.65, w * 0.65],
        pos: [w * 0.34, -h * 0.28],
        fill: opts.color1 || 'primary',
        fillOp: opts.cloudOp !== undefined ? opts.cloudOp : 14
      },
      {
        name: 'blob_bottom_left',
        t: 'ellipse',
        size: [w * 0.58, w * 0.58],
        pos: [-w * 0.34, h * 0.32],
        fill: opts.color2 || 'accent',
        fillOp: opts.cloudOp !== undefined ? opts.cloudOp : 16
      }
    ], { pos: [w / 2, h / 2] });
    S.applyBlur(clouds, 120);

    var flutes = [];
    var stripeW = opts.stripeW || 64;
    var count = Math.ceil(w / stripeW);
    for (var i = 0; i < count; i++) {
      if (i % 2 === 0) {
        var sx = -w / 2 + i * stripeW + stripeW / 2;
        flutes.push({
          name: 'flute_' + i,
          t: 'rect',
          size: [stripeW * 0.52, h],
          pos: [sx, 0],
          fill: [255, 255, 255],
          fillOp: opts.fluteOp !== undefined ? opts.fluteOp : 28
        });
      }
    }
    var fluteL = S.shape(comp, name + '_Flutes', flutes, { pos: [w / 2, h / 2] });

    clouds.inPoint = tIn;
    clouds.outPoint = tOut;
    fluteL.inPoint = tIn;
    fluteL.outPoint = tOut;
    return { clouds: clouds, flutes: fluteL };
  };

  // =========================================================================
  // 4. TRUE 3D PERSPECTIVE PANELS & STACKED CARDS
  // =========================================================================

  // Precomp 2D UI sach se roi nghieng 3D (threeDLayer = true) -> khong bao gio lech TrackMatte 3D!
  // opts: { name, w, h, round, pos ([x,y,z]), rotXKeys, rotYKeys, rotZKeys, posKeys, scaleKeys,
  //         tStart, tEnd, chromeBar, urlText, rimColor, glow, shadow, folder }
  S.tilted3DPanel = function (comp, mediaPath, opts) {
    opts = opts || {};
    var name = opts.name || 'Panel3D';
    var pw = opts.w || 1440;
    var ph = opts.h || 840;
    var pad = 40;
    var cw = pw + pad * 2;
    var ch = ph + pad * 2;
    var round = opts.round !== undefined ? opts.round : 26;
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;
    var dur = comp.duration;

    var pre = S.comp(name + '_PRE', cw, ch, dur, opts.folder || null, 'bg');
    var cx = cw / 2;
    var cy = ch / 2;

    // 1. Khung vien kinh ngoai
    var outerFrame = S.shape(pre, name + '_Rim', [
      {
        name: 'rim_bg',
        t: 'rect',
        size: [pw + 12, ph + 12],
        round: round + 5,
        fill: opts.rimFill || 'surface',
        fillOp: 95,
        stroke: opts.rimColor || 'primary',
        sw: opts.rimWidth !== undefined ? opts.rimWidth : 3,
        strokeOp: 65
      }
    ], { pos: [cx, cy] });

    // 2. Anh UI that Retina ben trong + Alpha Matte bo goc
    var headerH = (opts.chromeBar === true) ? 46 : 0;
    var imgAreaH = ph - headerH;
    var imgCy = cy + headerH / 2;

    if (opts.chromeBar === true) {
      S.shape(pre, name + '_TopBar', [
        {
          name: 'bar_bg',
          t: 'rect',
          size: [pw, headerH + round],
          round: round,
          pos: [0, round / 2],
          fill: 'surface2'
        },
        { name: 'dot1', t: 'ellipse', size: [11, 11], pos: [-pw / 2 + 26, 0], fill: [239, 68, 68] },
        { name: 'dot2', t: 'ellipse', size: [11, 11], pos: [-pw / 2 + 44, 0], fill: [245, 158, 11] },
        { name: 'dot3', t: 'ellipse', size: [11, 11], pos: [-pw / 2 + 62, 0], fill: [16, 185, 129] }
      ], { pos: [cx, cy - ph / 2 + headerH / 2] });

      if (opts.urlText) {
        S.text(pre, {
          name: name + '_Url',
          text: opts.urlText,
          size: 15,
          font: S.FONT.body,
          color: 'muted',
          just: 'C',
          pos: [cx, cy - ph / 2 + headerH / 2 + 5]
        });
      }
    }

    var imgLayer = S.addImage(pre, mediaPath, {
      name: name + '_Screen',
      pos: [cx, imgCy]
    });
    if (imgLayer) {
      var srcItem = S._mediaCache[mediaPath];
      if (srcItem && srcItem.width > 0 && srcItem.height > 0) {
        var coverScale = Math.max(pw / srcItem.width, imgAreaH / srcItem.height) * 100;
        S.setT(imgLayer, { scale: coverScale });
      }
      var matteL = S.shape(pre, name + '_Matte', [
        {
          name: 'm_rect',
          t: 'rect',
          size: [pw, imgAreaH],
          round: round,
          fill: [255, 255, 255]
        }
      ], { pos: [cx, imgCy] });
      matteL.moveBefore(imgLayer);
      try {
        if (typeof imgLayer.setTrackMatte === 'function') {
          imgLayer.setTrackMatte(matteL, TrackMatteType.ALPHA);
        } else {
          imgLayer.trackMatteType = TrackMatteType.ALPHA;
        }
      } catch (eTm) {
        try { imgLayer.trackMatteType = TrackMatteType.ALPHA; } catch (eTm2) {}
      }
      matteL.enabled = false;
    }

    // 3. Vien sang inner highlight manh tren cung
    S.shape(pre, name + '_InnerBorder', [
      {
        name: 'ib',
        t: 'rect',
        size: [pw, ph],
        round: round,
        stroke: [255, 255, 255],
        sw: 1.5,
        strokeOp: 22
      }
    ], { pos: [cx, cy] });

    // 4. Dat precomp vao comp chinh voi threeDLayer = true
    var L = comp.layers.add(pre);
    L.name = name + '_3D';
    S.report.layers++;

    var basePos = opts.pos || [comp.width / 2, comp.height / 2 + 40, 0];
    if (basePos.length === 2) basePos = [basePos[0], basePos[1], 0];

    S.setT(L, {
      threeD: true,
      parent: opts.parent || null,
      anchor: [cw / 2, ch / 2, 0],
      pos: basePos,
      scale: opts.scale !== undefined ? opts.scale : 92,
      rotX: opts.rotX !== undefined ? opts.rotX : 18,
      rotY: opts.rotY !== undefined ? opts.rotY : -12,
      rotZ: opts.rotZ !== undefined ? opts.rotZ : 0,
      inPoint: tIn,
      outPoint: tOut
    });

    if (opts.shadow !== false) {
      try {
        var sh = L.property('ADBE Effect Parade').addProperty('ADBE Drop Shadow');
        sh.property(1).setValue([0, 0, 0]);
        sh.property(2).setValue(135);
        sh.property(3).setValue(180);
        sh.property(4).setValue(34);
        sh.property(5).setValue(72);
      } catch (eSh) {}
    }
    if (opts.glow === true) {
      S.applyGlow(L, { radius: 48, intensity: 0.35 });
    }

    if (opts.posKeys) S.animSec(S.tr(L, 'ADBE Position'), opts.posKeys);
    if (opts.scaleKeys) S.animSec(S.tr(L, 'ADBE Scale'), opts.scaleKeys);
    if (opts.rotXKeys) S.animSec(S.tr(L, 'ADBE Rotate X'), opts.rotXKeys);
    if (opts.rotYKeys) S.animSec(S.tr(L, 'ADBE Rotate Y'), opts.rotYKeys);
    if (opts.rotZKeys) S.animSec(S.tr(L, 'ADBE Rotate Z'), opts.rotZKeys);
    if (opts.opKeys) S.animSec(S.tr(L, 'ADBE Opacity'), opts.opKeys);

    return { layer: L, precomp: pre, outerFrame: outerFrame, screen: imgLayer };
  };

  // Xep chong 3-4 the Bot / Feature xoe ra theo chieu sau Z & Y (Pin 3 Dink.ai)
  // cards: [{ title, subtitle, badge, fill, textColor }]
  S.stacked3DCards = function (comp, cards, opts) {
    opts = opts || {};
    if (!cards || cards.length === 0) return null;
    var name = opts.name || 'Stacked3D';
    var w = opts.w || 780;
    var h = opts.h || 118;
    var basePos = opts.pos || [comp.width / 2, comp.height * 0.62, 0];
    if (basePos.length === 2) basePos = [basePos[0], basePos[1], 0];
    var tStart = opts.tStart !== undefined ? opts.tStart : 0;
    var tEnd = opts.tEnd !== undefined ? opts.tEnd : comp.duration;
    var stepY = opts.stepY !== undefined ? opts.stepY : -74;
    var stepZ = opts.stepZ !== undefined ? opts.stepZ : 90;
    var tiltX = opts.rotX !== undefined ? opts.rotX : 14;

    var out = [];
    for (var i = cards.length - 1; i >= 0; i--) {
      var c = cards[i];
      var pre = S.comp(name + '_CardPre_' + (i + 1), w + 40, h + 40, comp.duration, opts.folder || null, 'bg');
      var cx = (w + 40) / 2;
      var cy = (h + 40) / 2;

      S.roundedCard(pre, {
        name: 'bg',
        pos: [cx, cy],
        w: w,
        h: h,
        round: 22,
        fill: c.fill || (i === 0 ? 'surface' : (i === 1 ? 'accent' : 'primary')),
        stroke: i === 0 ? 'primary' : [255, 255, 255],
        sw: 2,
        shadow: true,
        animType: 'none'
      });

      // Badge tron ben trai
      S.shape(pre, 'dot', [
        {
          name: 'd_bg',
          t: 'ellipse',
          size: [48, 48],
          fill: i === 0 ? 'primary' : [255, 255, 255],
          fillOp: i === 0 ? 100 : 24
        },
        {
          name: 'd_core',
          t: 'ellipse',
          size: [16, 16],
          fill: [255, 255, 255]
        }
      ], { pos: [cx - w / 2 + 46, cy] });

      var tCol = c.textColor || (i === 1 ? [8, 18, 38] : [255, 255, 255]);
      S.text(pre, {
        name: 'title',
        text: c.title || ('Module ' + (i + 1)),
        size: 26,
        font: S.FONT.bold,
        color: tCol,
        just: 'L',
        pos: [cx - w / 2 + 88, c.subtitle ? (cy - 6) : (cy + 9)]
      });

      if (c.subtitle) {
        S.text(pre, {
          name: 'sub',
          text: c.subtitle,
          size: 17,
          font: S.FONT.body,
          color: i === 1 ? [20, 42, 74] : 'muted',
          just: 'L',
          pos: [cx - w / 2 + 88, cy + 24]
        });
      }

      if (c.badge) {
        S.text(pre, {
          name: 'badge',
          text: c.badge,
          size: 16,
          font: S.FONT.bold,
          color: tCol,
          just: 'R',
          pos: [cx + w / 2 - 28, cy + 6]
        });
      }

      var L = comp.layers.add(pre);
      L.name = name + '_Item_' + (i + 1);
      S.report.layers++;

      var targetY = basePos[1] + i * stepY;
      var targetZ = basePos[2] + i * stepZ;
      var ti = tStart + i * 0.14;

      S.setT(L, {
        threeD: true,
        anchor: [cx, cy, 0],
        pos: [basePos[0], targetY, targetZ],
        rotX: tiltX,
        inPoint: tStart,
        outPoint: tEnd
      });

      S.animSec(S.tr(L, 'ADBE Position'), [
        [ti, [basePos[0], basePos[1] + 90, targetZ + 120]],
        [ti + 0.55, [basePos[0], targetY, targetZ], 'OVERSHOOT']
      ]);
      S.animSec(S.tr(L, 'ADBE Opacity'), [
        [ti, 0],
        [ti + 0.35, 100, 'SOFT']
      ]);
      out.push(L);
    }
    return out;
  };

  // =========================================================================
  // 5. GLASS COMMAND BAR (CTRL+K / ASK AI) & CIRCULAR ORBIT DIAGRAM
  // =========================================================================

  // Thanh lenh kinh mo Ctrl+K / Ask AI co ngoi sao 4 canh xoay + nut sang Glow (Pin 2, Pin 4 & OPA CRM)
  S.glassCommandBar = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'GlassCommandBar';
    var pos = opts.pos || [comp.width / 2, comp.height * 0.24];
    var w = opts.w || 960;
    var h = opts.h || 92;
    var round = Math.round(h / 2);
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;

    var pb = S.promptBox(comp, {
      name: name,
      pos: pos,
      w: w,
      h: h,
      round: round,
      text: opts.text || 'Tìm khách hàng, dự án hoặc giao việc tự động...',
      fontSize: opts.fontSize || 25,
      fill: opts.fill || 'surface',
      border: opts.border || 'primary',
      focusColor: opts.focusColor || 'accent',
      sparkleColor: opts.sparkleColor || 'accent',
      sparkleSize: 16,
      sendLabel: opts.actionLabel || '✦ Ask AI',
      sendW: opts.actionW || 148,
      sendH: h - 22,
      sendColor: opts.actionColor || 'primary',
      tIn: tIn,
      tTypeStart: opts.tTypeStart !== undefined ? opts.tTypeStart : (tIn + 0.35),
      typeDur: opts.typeDur !== undefined ? opts.typeDur : 1.35
    });

    // Glow nhe quanh focusRing & xoay ngoi sao AI 4 canh
    S.applyGlow(pb.focusRing, { radius: 38, intensity: 0.55 });
    S.animSec(S.tr(pb.sparkle, 'ADBE Rotate Z'), [
      [tIn, 0],
      [tOut, 180, 'SOFT']
    ]);

    // Cut in/out sach cho ca cac layer con cua pb.root va pb.sendBtn
    for (var cli = 1; cli <= comp.numLayers; cli++) {
      var cLyr = comp.layer(cli);
      if (cLyr === pb.root || cLyr === pb.sendBtn || cLyr.parent === pb.root || cLyr.parent === pb.sendBtn) {
        cLyr.inPoint = tIn;
        cLyr.outPoint = tOut;
      }
    }
    return pb;
  };

  // So do Quy dao tron xoay (Orbit Diagram) nhu trang chu opa.business & Pin 6 NeuraMade
  // nodes: [{ label, sub, color }]
  S.orbitDiagram = function (comp, nodes, opts) {
    opts = opts || {};
    nodes = nodes || [
      { label: 'AI Chatbot', color: 'primary' },
      { label: 'OPA CRM', color: 'accent' },
      { label: 'Meta & Ads', color: 'primary' },
      { label: 'Pancake POS', color: 'success' },
      { label: 'Data API', color: 'accent' },
      { label: 'Automation', color: 'primary' }
    ];
    var name = opts.name || 'OrbitDiagram';
    var center = opts.pos || [comp.width / 2, comp.height * 0.54];
    var rOuter = opts.radius || 280;
    var rInner = Math.round(rOuter * 0.62);
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;
    var rotDeg = opts.rotateDeg !== undefined ? opts.rotateDeg : 54;

    var root = S.nul(comp, name + '_ROOT', { pos: center });

    var rings = S.shape(comp, name + '_Rings', [
      {
        name: 'outer_orbit',
        t: 'ellipse',
        size: [rOuter * 2, rOuter * 2],
        stroke: opts.ringColor || 'primary',
        sw: 2,
        strokeOp: 42,
        dash: [10, 10]
      },
      {
        name: 'inner_orbit',
        t: 'ellipse',
        size: [rInner * 2, rInner * 2],
        stroke: opts.accentColor || 'accent',
        sw: 1.5,
        strokeOp: 30
      },
      {
        name: 'hub_aura',
        t: 'ellipse',
        size: [168, 168],
        fill: 'primary',
        fillOp: 22
      },
      {
        name: 'hub_core',
        t: 'ellipse',
        size: [124, 124],
        fill: 'primary',
        stroke: 'accent',
        sw: 3
      }
    ], { pos: [0, 0], parent: root });
    S.applyGlow(rings, { radius: 42, intensity: 0.45 });

    var centerTitle = S.text(comp, {
      name: name + '_HubTitle',
      text: opts.centerTitle || 'OPA',
      size: opts.centerSize || 34,
      font: S.FONT.head,
      color: [255, 255, 255],
      just: 'C',
      pos: [0, opts.centerSub ? -2 : 12],
      parent: root
    });

    var centerSub = null;
    if (opts.centerSub) {
      centerSub = S.text(comp, {
        name: name + '_HubSub',
        text: opts.centerSub,
        size: 15,
        font: S.FONT.bold,
        color: [224, 242, 254],
        just: 'C',
        pos: [0, 22],
        parent: root
      });
    }

    S.animSec(S.tr(root, 'ADBE Scale'), [
      [tIn, [82, 82]],
      [tIn + 0.55, [100, 100], 'OVERSHOOT']
    ]);

    // Moi ve tinh di chuyen theo cung tron bang keyframe muot -> chu luon nam ngang 100%!
    var satList = [];
    var n = nodes.length;
    var steps = 8;
    for (var i = 0; i < n; i++) {
      var nd = nodes[i];
      var baseAng = -90 + (360 / n) * i;
      var satRoot = S.nul(comp, name + '_Sat_' + (i + 1), {
        pos: [0, 0],
        parent: root
      });

      var pillW = opts.pillW || Math.max(192, nd.label.length * 11 + 60);
      var pillH = opts.pillH || 54;
      var satCard = S.roundedCard(comp, {
        name: name + '_SatCard_' + (i + 1),
        pos: [0, 0],
        w: pillW,
        h: pillH,
        round: Math.round(pillH / 2),
        fill: 'surface',
        stroke: nd.color || 'primary',
        sw: 2,
        shadow: true,
        animType: 'none',
        parent: satRoot
      });

      var dotL = S.shape(comp, name + '_SatDot_' + (i + 1), [
        { name: 'd', t: 'ellipse', size: [12, 12], fill: nd.color || 'accent' }
      ], { pos: [-pillW / 2 + 24, 0], parent: satRoot });

      var txtL = S.text(comp, {
        name: name + '_SatTxt_' + (i + 1),
        text: nd.label,
        size: 18,
        font: S.FONT.bold,
        color: 'text',
        just: 'L',
        pos: [-pillW / 2 + 42, 6],
        parent: satRoot
      });

      var pKeys = [];
      for (var s = 0; s <= steps; s++) {
        var frac = s / steps;
        var tCur = tIn + (tOut - tIn) * frac;
        var angRad = (baseAng + rotDeg * frac) * Math.PI / 180;
        var px = Math.round(Math.cos(angRad) * rOuter);
        var py = Math.round(Math.sin(angRad) * rOuter);
        if (s === 0) pKeys.push([tCur, [px, py]]);
        else pKeys.push([tCur, [px, py], 'LINEAR']);
      }
      S.animSec(S.tr(satRoot, 'ADBE Position'), pKeys);

      var popT = tIn + 0.12 + i * 0.08;
      S.animSec(S.tr(satRoot, 'ADBE Scale'), [
        [popT, [0, 0]],
        [popT + 0.42, [100, 100], 'OVERSHOOT']
      ]);

      var group = [satRoot, satCard, dotL, txtL];
      for (var gi = 0; gi < group.length; gi++) {
        group[gi].inPoint = tIn;
        group[gi].outPoint = tOut;
      }
      satList.push(satRoot);
    }

    root.inPoint = tIn;
    root.outPoint = tOut;
    rings.inPoint = tIn;
    rings.outPoint = tOut;
    centerTitle.inPoint = tIn;
    centerTitle.outPoint = tOut;
    if (centerSub) { centerSub.inPoint = tIn; centerSub.outPoint = tOut; }

    return { root: root, rings: rings, satellites: satList };
  };

  // Luoi Icon Tich hop nghieng 3D ("Connect any source" — Pin 2 Ask Kopdes & Pin 3 Dink.ai)
  S.integrationGrid3D = function (comp, items, opts) {
    opts = opts || {};
    items = items || [
      { code: 'PC', label: 'Pancake', color: 'primary' },
      { code: 'POS', label: 'Pancake POS', color: 'success' },
      { code: 'FB', label: 'Messenger', color: 'accent' },
      { code: 'ZL', label: 'Zalo OA', color: 'primary' },
      { code: 'QR', label: 'VietQR Auto', color: 'success' },
      { code: 'CRM', label: 'OPA CRM', color: 'accent' },
      { code: 'ADS', label: 'Meta Ads', color: 'primary' },
      { code: 'API', label: 'Data Webhook', color: 'accent' }
    ];
    var name = opts.name || 'IntegrationGrid3D';
    var cols = opts.cols || 4;
    var rows = Math.ceil(items.length / cols);
    var tileW = opts.tileW || 240;
    var tileH = opts.tileH || 148;
    var gap = opts.gap || 24;
    var gridW = cols * tileW + (cols - 1) * gap;
    var gridH = rows * tileH + (rows - 1) * gap;
    var cw = gridW + 120;
    var ch = gridH + 160;
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;

    var pre = S.comp(name + '_PRE', cw, ch, comp.duration, opts.folder || null, 'bg');
    var cx = cw / 2;
    var cy = ch / 2 + 20;

    S.roundedCard(pre, {
      name: 'container',
      pos: [cx, cy - 10],
      w: gridW + 72,
      h: gridH + 116,
      round: 28,
      fill: 'surface',
      stroke: 'border',
      sw: 2,
      shadow: true,
      animType: 'none'
    });

    if (opts.headerText !== false) {
      S.text(pre, {
        name: 'hdr',
        text: opts.headerText || 'Đồng bộ dữ liệu tức thì trên một luồng duy nhất',
        size: 22,
        font: S.FONT.semi,
        color: 'muted',
        just: 'C',
        pos: [cx, cy - gridH / 2 - 28]
      });
    }

    for (var i = 0; i < items.length; i++) {
      var r = Math.floor(i / cols);
      var c = i % cols;
      var tx = cx - gridW / 2 + c * (tileW + gap) + tileW / 2;
      var ty = cy - gridH / 2 + r * (tileH + gap) + tileH / 2 + 16;
      var it = items[i];
      var tPop = tIn + 0.15 + i * 0.06;

      var tRoot = S.nul(pre, 'tile_' + (i + 1), { pos: [tx, ty] });
      S.roundedCard(pre, {
        name: 'tbg_' + (i + 1),
        pos: [0, 0],
        w: tileW,
        h: tileH,
        round: 20,
        fill: 'surface2',
        stroke: it.color || 'primary',
        sw: 1.5,
        animType: 'none',
        parent: tRoot
      });

      S.shape(pre, 'tbadge_' + (i + 1), [
        { name: 'b', t: 'rect', size: [58, 58], round: 16, fill: it.color || 'primary', fillOp: 22, stroke: it.color || 'primary', sw: 2 }
      ], { pos: [0, -18], parent: tRoot });

      S.text(pre, {
        name: 'tcode_' + (i + 1),
        text: it.code || 'AI',
        size: 20,
        font: S.FONT.head,
        color: 'text',
        just: 'C',
        pos: [0, -11],
        parent: tRoot
      });

      S.text(pre, {
        name: 'tlbl_' + (i + 1),
        text: it.label,
        size: 18,
        font: S.FONT.bold,
        color: 'text',
        just: 'C',
        pos: [0, 42],
        parent: tRoot
      });

      S.animSec(S.tr(tRoot, 'ADBE Scale'), [
        [tPop, [75, 75]],
        [tPop + 0.4, [100, 100], 'OVERSHOOT']
      ]);
    }

    var L = comp.layers.add(pre);
    L.name = name + '_3D';
    S.report.layers++;
    var pos3 = opts.pos || [comp.width / 2, comp.height * 0.58, 0];
    if (pos3.length === 2) pos3 = [pos3[0], pos3[1], 0];

    S.setT(L, {
      threeD: true,
      anchor: [cw / 2, ch / 2, 0],
      pos: pos3,
      scale: opts.scale || 94,
      rotX: opts.rotX !== undefined ? opts.rotX : 20,
      rotY: opts.rotY !== undefined ? opts.rotY : -10,
      inPoint: tIn,
      outPoint: tOut
    });

    S.animSec(S.tr(L, 'ADBE Rotate Y'), [
      [tIn, opts.rotYFrom !== undefined ? opts.rotYFrom : -18],
      [tOut, opts.rotYTo !== undefined ? opts.rotYTo : 8, 'SOFT']
    ]);
    S.animSec(S.tr(L, 'ADBE Rotate X'), [
      [tIn, opts.rotXFrom !== undefined ? opts.rotXFrom : 26],
      [tOut, opts.rotXTo !== undefined ? opts.rotXTo : 12, 'SOFT']
    ]);
    return { layer: L, precomp: pre };
  };

  // =========================================================================
  // 6. KINETIC SELECTION HIGHLIGHT (OFFICELY) & BRAND END-CARD
  // =========================================================================

  // Tieu de 2 dong kem hieu ung boi chon tu khoa + thanh caret doc (Pin 1 Officely)
  S.selectionHighlightText = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'SelectionHeadline';
    var pos = opts.pos || [comp.width / 2, comp.height * 0.46];
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;
    var size = opts.size || 74;
    var lineGap = Math.round(size * 1.28);

    var line1 = S.maskRiseText(comp, {
      name: name + '_L1',
      text: opts.line1 || 'Đừng để dữ liệu rời rạc',
      size: size,
      font: S.FONT.head,
      color: 'text',
      just: 'C',
      pos: [pos[0], pos[1] - lineGap * 0.45],
      tStart: tIn,
      dur: 0.55
    });

    var l2Str = opts.line2 || 'làm chậm tốc độ tăng trưởng';
    var l2Y = pos[1] + lineGap * 0.55;
    var estW = opts.boxW || Math.round(l2Str.length * size * 0.55) + 44;
    var boxH = Math.round(size * 1.24);

    // Khung boi chon quet trai -> phai
    var selBox = S.shape(comp, name + '_SelectBox', [
      {
        name: 'sel_fill',
        t: 'rect',
        size: [estW, boxH],
        round: 14,
        fill: opts.selectColor || 'primary',
        fillOp: opts.selectOp !== undefined ? opts.selectOp : 18,
        stroke: opts.selectColor || 'primary',
        sw: 2.5,
        strokeOp: 65
      }
    ], {
      anchor: [-estW / 2, 0],
      pos: [pos[0] - estW / 2, l2Y - Math.round(size * 0.28)]
    });
    S.animSec(S.tr(selBox, 'ADBE Scale'), [
      [tIn + 0.28, [0, 100]],
      [tIn + 0.85, [100, 100], 'MASK']
    ]);

    var line2 = S.maskRiseText(comp, {
      name: name + '_L2',
      text: l2Str,
      size: size,
      font: S.FONT.head,
      color: opts.line2Color || 'primary',
      just: 'C',
      pos: [pos[0], l2Y],
      tStart: tIn + 0.16,
      dur: 0.55
    });

    // Thanh con tro doc truot doc theo mep phai khung boi chon
    var barL = S.shape(comp, name + '_CursorBar', [
      { name: 'bar', t: 'rect', size: [5, boxH + 10], round: 2, fill: opts.selectColor || 'primary' }
    ], {
      pos: [pos[0] - estW / 2, l2Y - Math.round(size * 0.28)]
    });
    S.animSec(S.tr(barL, 'ADBE Position'), [
      [tIn + 0.28, [pos[0] - estW / 2, l2Y - Math.round(size * 0.28)]],
      [tIn + 0.85, [pos[0] + estW / 2, l2Y - Math.round(size * 0.28)], 'MASK']
    ]);
    S.applyGlow(barL, { radius: 22, intensity: 0.6 });

    var all = [line1.text, line1.matte, selBox, line2.text, line2.matte, barL];
    for (var i = 0; i < all.length; i++) {
      if (all[i]) {
        all[i].inPoint = tIn;
        all[i].outPoint = tOut;
      }
    }
    return { line1: line1, line2: line2, selectBox: selBox, cursorBar: barL };
  };

  // End-Card thuong hieu chinh thuc OPA (Wordmark PNG + Halo Ring + Tagline + CTA Pill)
  S.opaBrandLockup = function (comp, opts) {
    opts = opts || {};
    var name = opts.name || 'OPABrandEnd';
    var pos = opts.pos || [comp.width / 2, comp.height / 2];
    var tIn = opts.tStart !== undefined ? opts.tStart : 0;
    var tOut = opts.tEnd !== undefined ? opts.tEnd : comp.duration;

    var halo = S.haloRing(comp, {
      name: name + '_Halo',
      pos: [comp.width / 2, comp.height * 1.18],
      radius: Math.round(comp.width * 0.42),
      rot: -90,
      tStart: tIn,
      tEnd: tOut
    });

    var root = S.nul(comp, name + '_ROOT', { pos: pos });

    var wmPath = opts.wordmarkPath || S.brandAsset('opa-wordmark.png');
    var wmL = S.addImage(comp, wmPath, {
      name: name + '_Wordmark',
      w: opts.logoW || 330,
      pos: [0, -114],
      parent: root
    });

    if (opts.productBadge) {
      var badgeW = opts.badgeW || Math.max(196, String(opts.productBadge).length * 10 + 48);
      S.roundedCard(comp, {
        name: name + '_BadgeBg',
        pos: [0, -14],
        w: badgeW,
        h: 40,
        round: 20,
        fill: 'surface2',
        stroke: 'primary',
        sw: 1.5,
        animType: 'none',
        parent: root
      });
      S.text(comp, {
        name: name + '_BadgeTxt',
        text: opts.productBadge,
        size: 16,
        font: S.FONT.bold,
        color: 'accent',
        just: 'C',
        pos: [0, -8],
        parent: root
      });
    }

    var headL = S.text(comp, {
      name: name + '_Headline',
      text: opts.headline || 'Marketing × Công Nghệ × AI Thực Chiến',
      size: opts.headlineSize || 46,
      font: S.FONT.head,
      color: 'text',
      just: 'C',
      pos: [0, 62],
      parent: root
    });

    var ctaRoot = S.nul(comp, name + '_CTA', { pos: [0, 146], parent: root });
    var ctaW = opts.ctaW || 390;
    var ctaBg = S.roundedCard(comp, {
      name: name + '_CTABg',
      pos: [0, 0],
      w: ctaW,
      h: 66,
      round: 33,
      fill: 'primary',
      stroke: 'accent',
      sw: 2,
      shadow: true,
      animType: 'none',
      parent: ctaRoot
    });
    S.applyGlow(ctaBg, { radius: 36, intensity: 0.55 });

    S.text(comp, {
      name: name + '_CTATxt',
      text: opts.ctaText || 'Trải nghiệm ngay →',
      size: 23,
      font: S.FONT.bold,
      color: [255, 255, 255],
      just: 'C',
      pos: [0, 8],
      parent: ctaRoot
    });

    if (opts.urlLabel) {
      S.text(comp, {
        name: name + '_Url',
        text: opts.urlLabel,
        size: 19,
        font: S.FONT.body,
        color: 'muted',
        just: 'C',
        pos: [0, 218],
        parent: root
      });
    }

    S.animSec(S.tr(root, 'ADBE Scale'), [
      [tIn, [88, 88]],
      [tIn + 0.65, [100, 100], 'BRAND']
    ]);
    S.animSec(S.tr(ctaRoot, 'ADBE Scale'), [
      [tIn + 0.35, [80, 80]],
      [tIn + 0.85, [100, 100], 'OVERSHOOT']
    ]);

    // Cut tat ca layer con cua root theo [tIn, tOut]
    for (var li = 1; li <= comp.numLayers; li++) {
      var lyr = comp.layer(li);
      if (lyr === root || lyr.parent === root || lyr.parent === ctaRoot) {
        lyr.inPoint = tIn;
        lyr.outPoint = tOut;
      }
    }

    return { root: root, halo: halo, wordmark: wmL, headline: headL, cta: ctaRoot };
  };

})(SAAS);
