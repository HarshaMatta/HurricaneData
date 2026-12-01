/**
 * North American HURDAT2 Climatology Interactive Map Viewer
 * Redesigned "Obsidian & Seafoam" + "Geist Precision" UI:
 * - Zero-CDN offline Canvas + SVG architecture
 * - Full-bleed 5° graticule with crisp coastlines & no bounding-box gray artifact
 * - Top-right 4-button floating stack (+, −, Reset View, Grid Toggle)
 * - Larger bottom-left legend card with 2×2 status grid
 * - Right inspector with 22px coordinate anchor, segmented tabs, unified 3-column KPI strips,
 *   full-word intensity table with semantic cumulative dimming fix, 8px speed bars with
 *   0px zero-bin rendering & Bars|Table toggle, and interactive emerald/amber polar compass rose
 */

const state = {
  catalog: null,
  basemap: null,
  activeBasin: 'atlantic',
  activeWindow: 'since_1966',
  activeMetricId: 'storm_count',
  activeSecondary: null,
  pinnedCell: null, // { lat_idx, lon_idx, center_lat, center_lon }
  hoveredCell: null, // { latIdx, lonIdx }
  currentLayer: null,
  activeTab: 'intensity', // 'intensity' | 'speed' | 'direction'
  showGrid: true,
  showEmptyBins: false,
  speedView: 'chart', // 'chart' | 'table'
  dirView: 'rose', // 'rose' | 'table'
  view: {
    centerLon: -68,
    centerLat: 26,
    zoom: 1.6,
  },
  cellDetailsCache: new Map(),
  activeLayerRequestId: 0,
};

let canvas, ctx, mapWrapper;
let isDragging = false;
let dragStart = { x: 0, y: 0 };
let viewStart = { centerLon: 0, centerLat: 0 };
let currentAbortController = null;
let activeCellData = null;

// Grid domain [0, 70°N) × [-180, -30°W)
const DOMAIN = {
  latMin: 0,
  latMax: 70,
  lonMin: -180,
  lonMax: -30,
  nLat: 70,
  nLon: 150,
};

// Status codes from climatology.viewer.adapter
const STATUS_VALID = 0;
const STATUS_VALID_ZERO = 1;
const STATUS_NO_OBSERVATIONS = 2;
const STATUS_UNDEFINED = 3;
const STATUS_NO_COVERAGE = 4;

const PURE_COUNT_METRICS = new Set([
  'storm_count',
  'exact_count',
  'speed_distinct_storms',
  'speed_segments',
  'speed_storm_hours',
  'speed_bin_hours',
  'heading_storm_hours',
  'heading_segments',
  'heading_sector_hours',
]);

const INTEGER_METRICS = new Set([
  'storm_count',
  'exact_count',
  'speed_distinct_storms',
  'speed_segments',
  'heading_segments',
]);

// Category display metadata (PRD Section 2.1 & 4.5)
const CATEGORY_META = {
  TD: { name: 'Tropical Depression', color: '#60A5FA' },
  TS: { name: 'Tropical Storm', color: '#34D399' },
  C1: { name: 'Category 1', color: '#FACC15' },
  C2: { name: 'Category 2', color: '#FB923C' },
  C3: { name: 'Category 3', color: '#F87171' },
  C4: { name: 'Category 4', color: '#E879F9' },
  C5: { name: 'Category 5', color: '#C084FC' },
};

const COMPASS_BEARINGS = {
  N: '337.5°–22.5°',
  NE: '22.5°–67.5°',
  E: '67.5°–112.5°',
  SE: '112.5°–157.5°',
  S: '157.5°–202.5°',
  SW: '202.5°–247.5°',
  W: '247.5°–292.5°',
  NW: '292.5°–337.5°',
};

// Color Palettes
const VIRIDIS_COLORS = [
  [68, 1, 84],
  [72, 35, 116],
  [64, 67, 135],
  [52, 94, 141],
  [41, 120, 142],
  [32, 144, 140],
  [34, 167, 132],
  [68, 190, 112],
  [121, 209, 81],
  [189, 222, 38],
  [253, 231, 37],
];

const PROB_COLORS = [
  [247, 252, 240],
  [224, 243, 219],
  [204, 235, 197],
  [168, 221, 181],
  [123, 204, 196],
  [78, 179, 211],
  [43, 140, 190],
  [8, 104, 172],
  [8, 64, 129],
];

function interpolatePalette(palette, t) {
  const clamped = Math.max(0, Math.min(1, t));
  const n = palette.length - 1;
  const idx = clamped * n;
  const i0 = Math.floor(idx);
  const i1 = Math.min(n, i0 + 1);
  const f = idx - i0;
  const c0 = palette[i0];
  const c1 = palette[i1];
  const r = Math.round(c0[0] + f * (c1[0] - c0[0]));
  const g = Math.round(c0[1] + f * (c1[1] - c0[1]));
  const b = Math.round(c0[2] + f * (c1[2] - c0[2]));
  return `rgb(${r}, ${g}, ${b})`;
}

function getCategoryScoreColor(score) {
  if (score < 0) {
    const t = Math.max(0, Math.min(1, (score + 1.0) / 1.0));
    const r = Math.round(56 + t * (241 - 56));
    const g = Math.round(189 + t * (245 - 189));
    const b = Math.round(248 + t * (249 - 248));
    return `rgb(${r}, ${g}, ${b})`;
  }
  const t = Math.max(0, Math.min(1, score / 5.0));
  const catPalette = [
    [241, 245, 249],
    [250, 204, 21],
    [249, 115, 22],
    [239, 68, 68],
    [185, 28, 28],
    [126, 34, 206],
  ];
  return interpolatePalette(catPalette, t);
}

function getBearingColor(deg) {
  const norm = ((deg % 360) + 360) % 360;
  return `hsl(${norm}, 85%, 55%)`;
}

// Mercator Projection (degree-scaled Y for conformal 1:1 aspect ratio)
const RAD_TO_DEG = 180.0 / Math.PI;
const DEG_TO_RAD = Math.PI / 180.0;

function mercatorLatToY(latDeg) {
  const clamped = Math.max(-85, Math.min(85, latDeg));
  const rad = clamped * DEG_TO_RAD;
  return Math.log(Math.tan(Math.PI / 4 + rad / 2)) * RAD_TO_DEG;
}

function mercatorYToLat(yDeg) {
  const yRad = yDeg * DEG_TO_RAD;
  const rad = 2 * Math.atan(Math.exp(yRad)) - Math.PI / 2;
  return rad * RAD_TO_DEG;
}

function getCompassPointLabel(deg) {
  if (deg === null || deg === undefined || Number.isNaN(deg)) return '--';
  const points = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
  const norm = ((deg % 360) + 360) % 360;
  const idx = Math.round(norm / 22.5) % 16;
  return `${norm.toFixed(1)}° ${points[idx]}`;
}

function getCellRegionLabel(latMin, lonMin, basin) {
  if (basin === 'pacific') {
    if (latMin >= 10 && latMin < 24 && lonMin >= -116 && lonMin < -92) {
      return 'Eastern North Pacific · 1° × 1° Grid Cell';
    }
    if (lonMin < -140) {
      return 'Central North Pacific · 1° × 1° Grid Cell';
    }
    return 'Northeast Pacific · 1° × 1° Grid Cell';
  }

  // Atlantic sub-basin classification
  if (latMin >= 18 && latMin < 31 && lonMin >= -98 && lonMin < -81) {
    return 'Gulf of Mexico · 1° × 1° Grid Cell';
  }
  if (latMin >= 9 && latMin < 22 && lonMin >= -89 && lonMin < -75) {
    return 'Western Caribbean · 1° × 1° Grid Cell';
  }
  if (latMin >= 9 && latMin < 22 && lonMin >= -75 && lonMin < -59) {
    return 'Eastern Caribbean · 1° × 1° Grid Cell';
  }
  if (latMin >= 21 && latMin < 28 && lonMin >= -80 && lonMin < -70) {
    return 'Bahamas · 1° × 1° Grid Cell';
  }
  if (latMin >= 25 && latMin < 36 && lonMin >= -82 && lonMin < -74) {
    return 'Southeast U.S. Coast · 1° × 1° Grid Cell';
  }
  if (latMin >= 36 && latMin < 46 && lonMin >= -77 && lonMin < -64) {
    return 'U.S. East Coast · 1° × 1° Grid Cell';
  }
  if (latMin >= 8 && latMin < 21 && lonMin >= -59 && lonMin < -20) {
    return 'Main Development Region · 1° × 1° Grid Cell';
  }
  if (latMin >= 21 && latMin < 42 && lonMin >= -70 && lonMin < -40) {
    return 'Western North Atlantic · 1° × 1° Grid Cell';
  }
  return 'North Atlantic · 1° × 1° Grid Cell';
}

// =========================================================================
// Bootstrap
// =========================================================================

document.addEventListener('DOMContentLoaded', async () => {
  canvas = document.getElementById('map-canvas');
  ctx = canvas.getContext('2d');
  mapWrapper = document.getElementById('map-wrapper');

  setupCanvasResolution();
  window.addEventListener('resize', () => {
    setupCanvasResolution();
    renderMap();
  });

  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => {
      setupCanvasResolution();
      renderMap();
    });
    ro.observe(mapWrapper);
  }

  setupEventListeners();

  try {
    const catResp = await fetch('/api/catalog');
    state.catalog = await catResp.json();

    populateCatalogUI();

    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.has('basin')) {
      const b = urlParams.get('basin');
      if (b === 'atlantic' || b === 'pacific') {
        state.activeBasin = b;
        if (b === 'pacific') {
          state.view = { centerLon: -125, centerLat: 20, zoom: 1.4 };
        }
      }
    }
    if (urlParams.has('metric')) {
      const m = urlParams.get('metric');
      if (state.catalog.metrics.some((item) => item.id === m)) {
        state.activeMetricId = m;
        document.getElementById('metric-select').value = m;
        updateSecondarySelector();
      }
    }
    if (urlParams.has('window')) {
      const w = urlParams.get('window');
      if (state.catalog.windows[w]) {
        state.activeWindow = w;
        document.getElementById('window-select').value = w;
      }
    }
    if (urlParams.has('secondary')) {
      const s = urlParams.get('secondary');
      const secSelect = document.getElementById('secondary-select');
      if (secSelect && Array.from(secSelect.options).some((o) => o.value === s)) {
        state.activeSecondary = s;
        secSelect.value = s;
      }
    }

    try {
      const baseResp = await fetch('/static/data/natural_earth_110m.json');
      state.basemap = await baseResp.json();
    } catch (e) {
      console.warn('Basemap failed to load:', e);
    }

    await loadActiveLayer();

    // Default reference cell [27, 28)°N × [-91, -90)°W (27.5°N, -90.5°W)
    let initLatIdx = state.activeBasin === 'pacific' ? 16 : 27;
    let initLonIdx = state.activeBasin === 'pacific' ? 80 : 89;

    if (urlParams.has('lat') && urlParams.has('lon')) {
      const latVal = parseFloat(urlParams.get('lat'));
      const lonVal = parseFloat(urlParams.get('lon'));
      if (
        !Number.isNaN(latVal) &&
        !Number.isNaN(lonVal) &&
        latVal >= DOMAIN.latMin &&
        latVal < DOMAIN.latMax &&
        lonVal >= DOMAIN.lonMin &&
        lonVal < DOMAIN.lonMax
      ) {
        initLatIdx = Math.floor(latVal) - DOMAIN.latMin;
        initLonIdx = Math.floor(lonVal) - DOMAIN.lonMin;
      }
    }

    if (urlParams.has('tab')) {
      const t = urlParams.get('tab');
      if (['intensity', 'speed', 'direction'].includes(t)) {
        switchTab(t);
      }
    }

    await selectCell(initLatIdx, initLonIdx);
    renderMap();
  } catch (err) {
    showAlert('Initialization failed: ' + err.message);
  }
});

function setupCanvasResolution() {
  const rect = mapWrapper.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0) return;
  const dpr = window.devicePixelRatio || 1;
  const targetW = Math.round(rect.width * dpr);
  const targetH = Math.round(rect.height * dpr);
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW;
    canvas.height = targetH;
  }
  ctx.resetTransform?.();
  ctx.scale(dpr, dpr);
}

// =========================================================================
// Catalog & Header Sync
// =========================================================================

function populateCatalogUI() {
  const cat = state.catalog;

  const decadesGroup = document.getElementById('optgroup-decades');
  decadesGroup.innerHTML = '';
  for (const winKey of Object.keys(cat.windows)) {
    if (winKey.endsWith('s')) {
      const opt = document.createElement('option');
      opt.value = winKey;
      opt.textContent = `${winKey} (${cat.windows[winKey].start_year}–${cat.windows[winKey].end_year})`;
      decadesGroup.appendChild(opt);
    }
  }

  const metricSelect = document.getElementById('metric-select');
  metricSelect.innerHTML = '';

  const families = {};
  for (const m of cat.metrics) {
    if (!families[m.family_label]) families[m.family_label] = [];
    families[m.family_label].push(m);
  }

  for (const famName of Object.keys(families)) {
    const optGroup = document.createElement('optgroup');
    optGroup.label = famName;
    for (const m of families[famName]) {
      const opt = document.createElement('option');
      opt.value = m.id;
      opt.textContent = `${m.display_label} (${m.unit})`;
      if (m.id === state.activeMetricId) opt.selected = true;
      optGroup.appendChild(opt);
    }
    metricSelect.appendChild(optGroup);
  }

  updateSecondarySelector();
  updateWindowSelectorAvailability();
  updateHeaderTitle();
}

function updateHeaderTitle() {
  const metric = state.catalog?.metrics?.find((m) => m.id === state.activeMetricId);
  const metricTitleElem = document.getElementById('header-metric-title');
  const contextSubElem = document.getElementById('header-context-subtitle');

  let title = metric ? metric.display_label : 'Eligible Storm Count';
  if (state.activeSecondary) {
    const secLabel = CATEGORY_META[state.activeSecondary]?.name || state.activeSecondary;
    title += ` · ${secLabel}`;
  }
  metricTitleElem.textContent = title;

  const basinName = state.activeBasin === 'atlantic' ? 'Atlantic Basin' : 'Pacific Basin (NE/NC)';
  const winObj = state.catalog?.windows?.[state.activeWindow];
  const cov = state.currentLayer?.effective_coverage;
  const winLabel = cov?.era_label || winObj?.label || state.activeWindow;
  const startYr = cov?.effective_start_year ?? winObj?.start_year ?? 1966;
  const endYr = cov?.effective_end_year ?? winObj?.end_year ?? 2025;
  contextSubElem.textContent = `${basinName} · ${winLabel} (${startYr}–${endYr})`;
}

function updateSecondarySelector() {
  const metric = state.catalog?.metrics?.find((m) => m.id === state.activeMetricId);
  const secItem = document.getElementById('secondary-item');
  const secSelect = document.getElementById('secondary-select');
  const secLabel = document.getElementById('secondary-label');

  if (metric && metric.secondary_selector) {
    secItem.style.display = 'flex';
    secLabel.textContent =
      metric.secondary_selector === 'category'
        ? 'Category'
        : metric.secondary_selector === 'speed_bin'
          ? 'Bin'
          : 'Sector';

    secSelect.innerHTML = '';
    for (const optVal of metric.secondary_options) {
      const opt = document.createElement('option');
      opt.value = optVal;
      opt.textContent = CATEGORY_META[optVal]?.name || optVal;
      if (optVal === (state.activeSecondary || metric.default_secondary)) {
        opt.selected = true;
      }
      secSelect.appendChild(opt);
    }
    state.activeSecondary = secSelect.value;
  } else {
    secItem.style.display = 'none';
    state.activeSecondary = null;
  }
}

function updateWindowSelectorAvailability() {
  const winSelect = document.getElementById('window-select');
  const avail = state.catalog?.availability?.[state.activeBasin] || {};
  for (const opt of winSelect.options) {
    const isAvail = avail[opt.value] !== false;
    opt.disabled = !isAvail;
    const baseText = opt.textContent.replace(' (No coverage)', '');
    opt.textContent = isAvail ? baseText : `${baseText} (No coverage)`;
  }
}

// =========================================================================
// Layer Data & Legend
// =========================================================================

async function loadActiveLayer() {
  const reqId = ++state.activeLayerRequestId;

  if (currentAbortController) {
    currentAbortController.abort();
  }
  currentAbortController = new AbortController();

  const url = new URL('/api/layer', window.location.origin);
  url.searchParams.set('basin', state.activeBasin);
  url.searchParams.set('window', state.activeWindow);
  url.searchParams.set('metric', state.activeMetricId);
  if (state.activeSecondary) {
    url.searchParams.set('secondary', state.activeSecondary);
  }

  try {
    const resp = await fetch(url, { signal: currentAbortController.signal });
    if (!resp.ok) {
      const errJson = await resp.json();
      throw new Error(errJson.error || 'Layer fetch failed');
    }
    const layerData = await resp.json();
    if (reqId !== state.activeLayerRequestId) return;

    state.currentLayer = layerData;
    updateHeaderTitle();
    updateLegend();

    if (state.pinnedCell) {
      await inspectCell(state.pinnedCell.lat_idx, state.pinnedCell.lon_idx);
    }

    renderMap();
  } catch (err) {
    if (err.name !== 'AbortError') {
      showAlert(`Error loading layer: ${err.message}`);
    }
  }
}

function updateLegend() {
  const layer = state.currentLayer;
  if (!layer) return;

  const metricDef = state.catalog?.metrics?.find((m) => m.id === state.activeMetricId);
  const legendTitle = document.getElementById('legend-title');
  const legendUnit = document.getElementById('legend-unit');
  const legendGradient = document.getElementById('legend-gradient');
  const legendTicks = document.getElementById('legend-ticks');

  let title = metricDef ? metricDef.display_label : 'Metric';
  if (state.activeSecondary) {
    const secName = CATEGORY_META[state.activeSecondary]?.name || state.activeSecondary;
    title += ` (${secName})`;
  }
  legendTitle.textContent = title;
  legendUnit.textContent = layer.unit;

  let minVal, maxVal;
  if (layer.scale_policy === 'fixed_0_100') {
    minVal = 0;
    maxVal = 100;
  } else if (layer.scale_policy === 'fixed_0_1') {
    minVal = 0;
    maxVal = 1.0;
  } else if (layer.scale_policy === 'diverging_category') {
    minVal = -1.0;
    maxVal = 5.0;
  } else if (layer.scale_policy === 'cyclic_360' || layer.scale_policy === 'linear_arc_width') {
    minVal = 0;
    maxVal = 360;
  } else {
    minVal = layer.min_val !== null ? layer.min_val : 0;
    maxVal = layer.max_val !== null ? layer.max_val : 1;
    if (minVal === maxVal) maxVal = minVal + 1;
  }

  layer._renderMin = minVal;
  layer._renderMax = maxVal;

  if (layer.scale_policy === 'cyclic_360') {
    legendGradient.style.background =
      'linear-gradient(90deg, hsl(0, 85%, 55%), hsl(60, 85%, 55%), hsl(120, 85%, 55%), ' +
      'hsl(180, 85%, 55%), hsl(240, 85%, 55%), hsl(300, 85%, 55%), hsl(360, 85%, 55%))';
    legendTicks.innerHTML = '<span>0° (N)</span><span>90°</span><span>180°</span><span>270°</span><span>360°</span>';
  } else if (layer.scale_policy === 'diverging_category') {
    legendGradient.style.background =
      'linear-gradient(90deg, rgb(56, 189, 248) 0%, rgb(241, 245, 249) 16.7%, rgb(250, 204, 21) 33.3%, ' +
      'rgb(249, 115, 22) 50%, rgb(239, 68, 68) 66.7%, rgb(185, 28, 28) 83.3%, rgb(126, 34, 206) 100%)';
    legendTicks.innerHTML = '<span>TD (-1)</span><span>TS (0)</span><span>C1</span><span>C2</span><span>C3</span><span>C4</span><span>C5 (+5)</span>';
  } else if (layer.scale_policy === 'fixed_0_100') {
    legendGradient.style.background =
      'linear-gradient(90deg, rgb(247, 252, 240), rgb(123, 204, 196), rgb(8, 64, 129))';
    legendTicks.innerHTML = '<span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span>';
  } else if (layer.scale_policy === 'fixed_0_1') {
    legendGradient.style.background =
      'linear-gradient(90deg, #440154 0%, #3b528b 28%, #21918c 55%, #5ec962 80%, #fde725 100%)';
    legendTicks.innerHTML = '<span>0.00</span><span>0.25</span><span>0.50</span><span>0.75</span><span>1.00</span>';
  } else {
    legendGradient.style.background =
      'linear-gradient(90deg, #440154 0%, #3b528b 28%, #21918c 55%, #5ec962 80%, #fde725 100%)';
    const step = (maxVal - minVal) / 4;
    const isInt = INTEGER_METRICS.has(layer.metric_id);
    const fmtTick = (val) => (isInt ? Math.round(val).toString() : formatNum(val));
    legendTicks.innerHTML = `
      <span>${fmtTick(minVal)}</span>
      <span>${fmtTick(minVal + step)}</span>
      <span>${fmtTick(minVal + 2 * step)}</span>
      <span>${fmtTick(minVal + 3 * step)}</span>
      <span>${fmtTick(maxVal)}</span>
    `;
  }
}

function formatNum(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return '--';
  if (Math.abs(v) >= 100) return v.toFixed(0);
  if (Math.abs(v) >= 10) return v.toFixed(1);
  return v.toFixed(2);
}

// =========================================================================
// Map Canvas Rendering (Obsidian Ocean + Full-Bleed Graticule + Crisp Coasts)
// =========================================================================

function getCoordTransform(width, height) {
  const minX = DOMAIN.lonMin;
  const maxX = DOMAIN.lonMax;
  const spanX = maxX - minX;

  const minY = mercatorLatToY(DOMAIN.latMin);
  const maxY = mercatorLatToY(DOMAIN.latMax);
  const spanY = maxY - minY;

  const centerX = state.view.centerLon;
  const centerY = mercatorLatToY(state.view.centerLat);

  const baseScale = Math.min(width / spanX, height / spanY);
  const scale = baseScale * state.view.zoom;

  function toScreen(lon, lat) {
    const x = width / 2 + (lon - centerX) * scale;
    const yProj = mercatorLatToY(lat);
    const y = height / 2 - (yProj - centerY) * scale;
    return { x, y };
  }

  function toGeo(screenX, screenY) {
    const lon = centerX + (screenX - width / 2) / scale;
    const yProj = centerY - (screenY - height / 2) / scale;
    const lat = mercatorYToLat(yProj);
    return { lon, lat };
  }

  return { toScreen, toGeo, scale, width, height };
}

function renderMap() {
  if (!ctx) return;
  const rect = mapWrapper.getBoundingClientRect();
  const width = rect.width;
  const height = rect.height;
  if (width === 0 || height === 0) return;

  // 1. Ocean Canvas Background (#0A0B0D)
  ctx.fillStyle = '#0A0B0D';
  ctx.fillRect(0, 0, width, height);

  const transform = getCoordTransform(width, height);

  // 2. Full-Bleed 5° Graticule (no rectangular domain cutoff)
  drawFullBleedGraticule(transform);

  // 3. Landmass Polygons (#14171F)
  drawLandPolygons(transform);

  // 4. Populated 1° Climatology Raster Cells (zero-observation & pure-zero cells stay transparent)
  drawRasterCells(transform);

  // 5. Optional 1° Grid Lines when zoomed in
  if (state.showGrid && transform.scale >= 7) {
    drawFineGridLines(transform);
  }

  // 6. Coastlines & Boundaries on top so land contours remain razor-sharp
  drawCoastlinesAndBoundaries(transform);

  // 7. Hover Cell Outline
  if (state.hoveredCell) {
    drawCellOutline(transform, state.hoveredCell.latIdx, state.hoveredCell.lonIdx, 'rgba(255, 255, 255, 0.85)', 1.2, false);
  }

  // 8. Selected Cell Highlight (2px white outline with subtle glow)
  if (state.pinnedCell) {
    drawCellOutline(transform, state.pinnedCell.lat_idx, state.pinnedCell.lon_idx, '#FFFFFF', 2.0, true);
  }
}

function drawFullBleedGraticule(t) {
  const topLeft = t.toGeo(0, 0);
  const bottomRight = t.toGeo(t.width, t.height);

  const lonStart = Math.floor(Math.max(-180, topLeft.lon) / 5) * 5;
  const lonEnd = Math.ceil(Math.min(180, bottomRight.lon) / 5) * 5;
  const latMin = Math.floor(Math.max(-80, bottomRight.lat) / 5) * 5;
  const latMax = Math.ceil(Math.min(80, topLeft.lat) / 5) * 5;

  ctx.save();
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.045)';
  ctx.lineWidth = 0.7;

  for (let lon = lonStart; lon <= lonEnd; lon += 5) {
    const pTop = t.toScreen(lon, latMax);
    const pBottom = t.toScreen(lon, latMin);
    ctx.beginPath();
    ctx.moveTo(pTop.x, Math.max(0, pTop.y));
    ctx.lineTo(pBottom.x, Math.min(t.height, pBottom.y));
    ctx.stroke();
  }

  for (let lat = latMin; lat <= latMax; lat += 5) {
    const pLeft = t.toScreen(lonStart, lat);
    const pRight = t.toScreen(lonEnd, lat);
    ctx.beginPath();
    ctx.moveTo(Math.max(0, pLeft.x), pLeft.y);
    ctx.lineTo(Math.min(t.width, pRight.x), pRight.y);
    ctx.stroke();
  }

  ctx.restore();
}

function drawLandPolygons(t) {
  if (!state.basemap || !state.basemap.features) return;

  ctx.save();
  ctx.fillStyle = '#14171F';
  for (const feature of state.basemap.features) {
    if (feature.properties?.kind === 'land') {
      const geom = feature.geometry;
      if (!geom) continue;
      if (geom.type === 'Polygon') {
        fillGeoPolygon(t, geom.coordinates);
      } else if (geom.type === 'MultiPolygon') {
        for (const poly of geom.coordinates) {
          fillGeoPolygon(t, poly);
        }
      }
    }
  }
  ctx.restore();
}

function drawCoastlinesAndBoundaries(t) {
  if (!state.basemap || !state.basemap.features) return;

  ctx.save();
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  // Subtle internal country borders
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.06)';
  ctx.lineWidth = 0.6;
  for (const feature of state.basemap.features) {
    if (feature.properties?.kind === 'boundary') {
      const geom = feature.geometry;
      if (geom) drawGeometryLines(t, geom);
    }
  }

  // Crisp coastlines
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.14)';
  ctx.lineWidth = 0.75;
  for (const feature of state.basemap.features) {
    if (feature.properties?.kind === 'coastline') {
      const geom = feature.geometry;
      if (geom) drawGeometryLines(t, geom);
    }
  }

  ctx.restore();
}

function fillGeoPolygon(t, rings) {
  ctx.beginPath();
  for (const ring of rings) {
    let first = true;
    for (const pt of ring) {
      let lon = pt[0];
      const lat = pt[1];
      if (lon > 120) lon -= 360;
      const p = t.toScreen(lon, lat);
      if (first) {
        ctx.moveTo(p.x, p.y);
        first = false;
      } else {
        ctx.lineTo(p.x, p.y);
      }
    }
    ctx.closePath();
  }
  ctx.fill();
}

function drawGeometryLines(t, geom) {
  if (geom.type === 'LineString') {
    drawLineString(t, geom.coordinates);
  } else if (geom.type === 'MultiLineString') {
    for (const line of geom.coordinates) {
      drawLineString(t, line);
    }
  }
}

function drawLineString(t, coords) {
  ctx.beginPath();
  let first = true;
  let prevLon = null;
  for (const pt of coords) {
    let lon = pt[0];
    const lat = pt[1];
    if (lon > 120) lon -= 360;

    if (prevLon !== null && Math.abs(lon - prevLon) > 180) {
      first = true;
    }
    prevLon = lon;

    const p = t.toScreen(lon, lat);
    if (first) {
      ctx.moveTo(p.x, p.y);
      first = false;
    } else {
      ctx.lineTo(p.x, p.y);
    }
  }
  ctx.stroke();
}

function drawRasterCells(t) {
  const layer = state.currentLayer;
  if (!layer || !layer.values) return;

  const minVal = layer._renderMin ?? 0;
  const maxVal = layer._renderMax ?? 1;
  const range = maxVal - minVal > 0 ? maxVal - minVal : 1;
  const isPureCount = PURE_COUNT_METRICS.has(layer.metric_id);

  ctx.save();
  for (let latIdx = 0; latIdx < DOMAIN.nLat; latIdx++) {
    const lat0 = DOMAIN.latMin + latIdx;
    const lat1 = lat0 + 1;

    for (let lonIdx = 0; lonIdx < DOMAIN.nLon; lonIdx++) {
      const lon0 = DOMAIN.lonMin + lonIdx;
      const lon1 = lon0 + 1;

      const flatIdx = latIdx * DOMAIN.nLon + lonIdx;
      const status = layer.status[flatIdx];
      const val = layer.values[flatIdx];
      const sample = layer.sample_values[flatIdx];

      const pTopLeft = t.toScreen(lon0, lat1);
      const pBottomRight = t.toScreen(lon1, lat0);
      const cellW = pBottomRight.x - pTopLeft.x;
      const cellH = pBottomRight.y - pTopLeft.y;

      if (pBottomRight.x < 0 || pTopLeft.x > t.width || pBottomRight.y < 0 || pTopLeft.y > t.height) {
        continue;
      }

      let fillColor = null;
      let fillAlpha = 0.85;

      if (status === STATUS_UNDEFINED) {
        fillColor = 'rgba(139, 92, 246, 0.78)';
        fillAlpha = 1.0;
      } else if (status === STATUS_VALID_ZERO) {
        // Only highlight Valid 0 when observations actually exist (e.g., C4+ = 0% in an active cell).
        // Pure zero-count cells (sample === 0) remain transparent so no bounding rectangle appears.
        if (!isPureCount && sample > 0) {
          fillColor = '#1E222B';
          fillAlpha = 0.88;
        }
      } else if (status === STATUS_VALID && val !== null) {
        if (layer.scale_policy === 'cyclic_360') {
          fillColor = getBearingColor(val);
        } else if (layer.scale_policy === 'diverging_category') {
          fillColor = getCategoryScoreColor(val);
        } else if (layer.scale_policy === 'fixed_0_100') {
          const normT = Math.max(0, Math.min(1, val / 100.0));
          fillColor = interpolatePalette(PROB_COLORS, normT);
        } else {
          const normT = Math.max(0, Math.min(1, (val - minVal) / range));
          fillColor = interpolatePalette(VIRIDIS_COLORS, normT);
        }
      }

      if (fillColor) {
        ctx.globalAlpha = fillAlpha;
        ctx.fillStyle = fillColor;
        ctx.fillRect(pTopLeft.x, pTopLeft.y, cellW + 0.35, cellH + 0.35);

        if (state.showGrid) {
          ctx.globalAlpha = 1.0;
          ctx.strokeStyle = 'rgba(10, 11, 13, 0.35)';
          ctx.lineWidth = 0.5;
          ctx.strokeRect(pTopLeft.x, pTopLeft.y, cellW, cellH);
        }
      }
    }
  }
  ctx.restore();
}

function drawFineGridLines(t) {
  const topLeft = t.toGeo(0, 0);
  const bottomRight = t.toGeo(t.width, t.height);

  const lonStart = Math.max(DOMAIN.lonMin, Math.floor(topLeft.lon));
  const lonEnd = Math.min(DOMAIN.lonMax, Math.ceil(bottomRight.lon));
  const latMin = Math.max(DOMAIN.latMin, Math.floor(bottomRight.lat));
  const latMax = Math.min(DOMAIN.latMax, Math.ceil(topLeft.lat));

  ctx.save();
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.035)';
  ctx.lineWidth = 0.5;

  for (let lon = lonStart; lon <= lonEnd; lon += 1) {
    const pTop = t.toScreen(lon, latMax);
    const pBottom = t.toScreen(lon, latMin);
    ctx.beginPath();
    ctx.moveTo(pTop.x, pTop.y);
    ctx.lineTo(pBottom.x, pBottom.y);
    ctx.stroke();
  }

  for (let lat = latMin; lat <= latMax; lat += 1) {
    const pLeft = t.toScreen(lonStart, lat);
    const pRight = t.toScreen(lonEnd, lat);
    ctx.beginPath();
    ctx.moveTo(pLeft.x, pLeft.y);
    ctx.lineTo(pRight.x, pRight.y);
    ctx.stroke();
  }
  ctx.restore();
}

function drawCellOutline(t, latIdx, lonIdx, strokeStyle, lineWidth, withGlow) {
  const lat0 = DOMAIN.latMin + latIdx;
  const lat1 = lat0 + 1;
  const lon0 = DOMAIN.lonMin + lonIdx;
  const lon1 = lon0 + 1;

  const pTopLeft = t.toScreen(lon0, lat1);
  const pBottomRight = t.toScreen(lon1, lat0);
  const cellW = pBottomRight.x - pTopLeft.x;
  const cellH = pBottomRight.y - pTopLeft.y;

  ctx.save();
  ctx.strokeStyle = strokeStyle;
  ctx.lineWidth = lineWidth;
  if (withGlow) {
    ctx.shadowColor = 'rgba(255, 255, 255, 0.65)';
    ctx.shadowBlur = 6;
  }
  ctx.strokeRect(pTopLeft.x - 0.5, pTopLeft.y - 0.5, cellW + 1, cellH + 1);
  ctx.restore();
}

// =========================================================================
// Interactions & Event Listeners
// =========================================================================

function setupEventListeners() {
  document.getElementById('window-select').addEventListener('change', async (e) => {
    state.activeWindow = e.target.value;
    await loadActiveLayer();
  });

  document.getElementById('metric-select').addEventListener('change', async (e) => {
    state.activeMetricId = e.target.value;
    updateSecondarySelector();

    const metricObj = state.catalog?.metrics?.find((m) => m.id === state.activeMetricId);
    if (metricObj) {
      if (metricObj.family.startsWith('speed') || metricObj.family === 'motion_sample') {
        switchTab('speed');
      } else if (metricObj.family.startsWith('heading')) {
        switchTab('direction');
      } else {
        switchTab('intensity');
      }
    }

    await loadActiveLayer();
  });

  document.getElementById('secondary-select').addEventListener('change', async (e) => {
    state.activeSecondary = e.target.value;
    await loadActiveLayer();
  });

  // Top-right 4-button map control stack
  document.getElementById('zoom-in-btn').addEventListener('click', () => zoomBy(1.3));
  document.getElementById('zoom-out-btn').addEventListener('click', () => zoomBy(0.77));
  document.getElementById('reset-view-btn').addEventListener('click', resetExtent);
  document.getElementById('toggle-grid-btn').addEventListener('click', (e) => {
    state.showGrid = !state.showGrid;
    e.currentTarget.classList.toggle('active', state.showGrid);
    e.currentTarget.setAttribute('aria-pressed', state.showGrid.toString());
    renderMap();
  });

  // Segmented tabs
  document.querySelectorAll('.segmented-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      switchTab(btn.dataset.tab);
      closeInfoPopovers();
    });
  });

  // Speed empty bins inline toggle
  document.getElementById('toggle-empty-bins-btn').addEventListener('click', () => {
    state.showEmptyBins = !state.showEmptyBins;
    renderSpeedHistogram();
  });

  // Speed Bars | Table toggle
  document.querySelectorAll('[data-speed-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.speedView = btn.dataset.speedView;
      document.querySelectorAll('[data-speed-view]').forEach((b) => {
        b.classList.toggle('active', b.dataset.speedView === state.speedView);
      });
      document.getElementById('speed-bars-view').classList.toggle('hidden', state.speedView !== 'chart');
      document.getElementById('speed-table-view').classList.toggle('hidden', state.speedView !== 'table');
    });
  });

  // Direction Rose | Table toggle
  document.querySelectorAll('[data-dir-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.dirView = btn.dataset.dirView;
      document.querySelectorAll('[data-dir-view]').forEach((b) => {
        b.classList.toggle('active', b.dataset.dirView === state.dirView);
      });
      document.getElementById('dir-rose-view').classList.toggle('hidden', state.dirView !== 'rose');
      document.getElementById('dir-table-view').classList.toggle('hidden', state.dirView !== 'table');
    });
  });

  // Info popovers
  document.getElementById('speed-info-btn').addEventListener('click', (e) => {
    e.stopPropagation();
    togglePopover('speed-info-popover', 'speed-info-btn');
  });

  document.getElementById('dir-info-btn').addEventListener('click', (e) => {
    e.stopPropagation();
    togglePopover('dir-info-popover', 'dir-info-btn');
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.info-popover')) {
      closeInfoPopovers();
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeInfoPopovers();
    }
  });

  // Copy Cell Summary button
  document.getElementById('copy-cell-btn').addEventListener('click', copyCellSummary);

  // Alert close
  document.getElementById('alert-close')?.addEventListener('click', () => {
    document.getElementById('alert-banner').style.display = 'none';
  });

  setupCanvasInteractions();
}

function togglePopover(popoverId, btnId) {
  const pop = document.getElementById(popoverId);
  const btn = document.getElementById(btnId);
  const wasOpen = pop.classList.contains('open');
  closeInfoPopovers();
  if (!wasOpen) {
    pop.classList.add('open');
    btn?.setAttribute('aria-expanded', 'true');
  }
}

function closeInfoPopovers() {
  document.getElementById('speed-info-popover')?.classList.remove('open');
  document.getElementById('dir-info-popover')?.classList.remove('open');
  document.getElementById('speed-info-btn')?.setAttribute('aria-expanded', 'false');
  document.getElementById('dir-info-btn')?.setAttribute('aria-expanded', 'false');
}

function switchTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll('.segmented-btn').forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-selected', active ? 'true' : 'false');
  });
  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('hidden', panel.id !== `pane-${tabName}`);
  });
}

function zoomBy(factor) {
  state.view.zoom = Math.max(0.75, Math.min(14.0, state.view.zoom * factor));
  renderMap();
}

function resetExtent() {
  if (state.activeBasin === 'pacific') {
    state.view = { centerLon: -125, centerLat: 20, zoom: 1.4 };
  } else {
    state.view = { centerLon: -68, centerLat: 26, zoom: 1.6 };
  }
  renderMap();
}

function setupCanvasInteractions() {
  const tooltip = document.getElementById('hover-tooltip');

  mapWrapper.addEventListener('mousedown', (e) => {
    if (e.target !== canvas) return;
    isDragging = true;
    dragStart = { x: e.clientX, y: e.clientY };
    viewStart = { centerLon: state.view.centerLon, centerLat: state.view.centerLat };
    mapWrapper.classList.add('panning');
  });

  window.addEventListener('mousemove', (e) => {
    if (isDragging) {
      const dx = e.clientX - dragStart.x;
      const dy = e.clientY - dragStart.y;
      const rect = mapWrapper.getBoundingClientRect();
      const transform = getCoordTransform(rect.width, rect.height);

      state.view.centerLon = viewStart.centerLon - dx / transform.scale;
      const yStart = mercatorLatToY(viewStart.centerLat);
      const yNew = yStart + dy / transform.scale;
      state.view.centerLat = Math.max(-60, Math.min(75, mercatorYToLat(yNew)));
      renderMap();
    } else if (e.target === canvas) {
      handlePointerHover(e);
    }
  });

  window.addEventListener('mouseup', () => {
    if (isDragging) {
      isDragging = false;
      mapWrapper.classList.remove('panning');
    }
  });

  mapWrapper.addEventListener('click', (e) => {
    if (e.target !== canvas) return;
    const dist = Math.hypot(e.clientX - dragStart.x, e.clientY - dragStart.y);
    if (dist < 5) {
      handlePointerClick(e);
    }
  });

  let touchStartDist = 0;
  mapWrapper.addEventListener(
    'touchstart',
    (e) => {
      if (e.target !== canvas) return;
      if (e.touches.length === 1) {
        const t = e.touches[0];
        isDragging = true;
        dragStart = { x: t.clientX, y: t.clientY };
        viewStart = { centerLon: state.view.centerLon, centerLat: state.view.centerLat };
      } else if (e.touches.length === 2) {
        touchStartDist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
      }
    },
    { passive: true }
  );

  mapWrapper.addEventListener(
    'touchmove',
    (e) => {
      if (e.touches.length === 1 && isDragging) {
        const t = e.touches[0];
        const dx = t.clientX - dragStart.x;
        const dy = t.clientY - dragStart.y;
        const rect = mapWrapper.getBoundingClientRect();
        const transform = getCoordTransform(rect.width, rect.height);
        state.view.centerLon = viewStart.centerLon - dx / transform.scale;
        const yStart = mercatorLatToY(viewStart.centerLat);
        const yNew = yStart + dy / transform.scale;
        state.view.centerLat = Math.max(-60, Math.min(75, mercatorYToLat(yNew)));
        renderMap();
      } else if (e.touches.length === 2) {
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        if (touchStartDist > 0) {
          zoomBy(dist / touchStartDist);
          touchStartDist = dist;
        }
      }
    },
    { passive: true }
  );

  mapWrapper.addEventListener('touchend', (e) => {
    if (e.touches.length === 0) isDragging = false;
  });

  mapWrapper.addEventListener(
    'wheel',
    (e) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.15 : 0.87;
      zoomBy(factor);
    },
    { passive: false }
  );

  mapWrapper.addEventListener('mouseleave', () => {
    state.hoveredCell = null;
    tooltip.style.opacity = '0';
    renderMap();
  });
}

function handlePointerHover(e) {
  const rect = mapWrapper.getBoundingClientRect();
  const screenX = e.clientX - rect.left;
  const screenY = e.clientY - rect.top;

  const transform = getCoordTransform(rect.width, rect.height);
  const geo = transform.toGeo(screenX, screenY);
  const lat = geo.lat;
  const lon = geo.lon;
  const tooltip = document.getElementById('hover-tooltip');

  if (lat >= DOMAIN.latMin && lat < DOMAIN.latMax && lon >= DOMAIN.lonMin && lon < DOMAIN.lonMax) {
    const latIdx = Math.floor(lat);
    const lonIdx = Math.floor(lon) - DOMAIN.lonMin;
    state.hoveredCell = { latIdx, lonIdx };

    const lat0 = DOMAIN.latMin + latIdx;
    const lon0 = DOMAIN.lonMin + lonIdx;
    document.getElementById('tooltip-cell').textContent = `${lat0}–${lat0 + 1}°N · ${Math.abs(lon0)}–${Math.abs(lon0 + 1)}°W`;

    const layer = state.currentLayer;
    if (layer) {
      const flatIdx = latIdx * DOMAIN.nLon + lonIdx;
      const status = layer.status[flatIdx];
      const val = layer.values[flatIdx];
      const sample = layer.sample_values[flatIdx];
      const valElem = document.getElementById('tooltip-value');
      const sampleElem = document.getElementById('tooltip-sample');

      if (status === STATUS_NO_COVERAGE) {
        valElem.textContent = 'No Coverage';
        sampleElem.textContent = 'Window outside basin record';
      } else if (status === STATUS_NO_OBSERVATIONS) {
        valElem.textContent = 'No Observations';
        sampleElem.textContent = `0 ${layer.sample_unit}`;
      } else if (status === STATUS_UNDEFINED) {
        valElem.textContent = 'Undefined';
        sampleElem.textContent = `Sample: ${sample} ${layer.sample_unit}`;
      } else if (status === STATUS_VALID_ZERO) {
        const zeroText = INTEGER_METRICS.has(layer.metric_id) ? '0' : '0.0';
        valElem.textContent = `${zeroText} ${layer.unit}`;
        sampleElem.textContent = sample > 0 ? `Valid 0 · Sample: ${sample} ${layer.sample_unit}` : `0 ${layer.sample_unit}`;
      } else {
        const displayVal = INTEGER_METRICS.has(layer.metric_id) ? Math.round(val).toString() : formatNum(val);
        valElem.textContent = `${displayVal} ${layer.unit}`;
        sampleElem.textContent = `Sample: ${sample} ${layer.sample_unit}`;
      }
    }

    tooltip.style.left = `${Math.min(window.innerWidth - 220, e.clientX + 14)}px`;
    tooltip.style.top = `${Math.max(12, e.clientY - 12)}px`;
    tooltip.style.opacity = '1';
    renderMap();
  } else {
    state.hoveredCell = null;
    tooltip.style.opacity = '0';
    renderMap();
  }
}

function handlePointerClick(e) {
  const rect = mapWrapper.getBoundingClientRect();
  const screenX = e.clientX - rect.left;
  const screenY = e.clientY - rect.top;

  const transform = getCoordTransform(rect.width, rect.height);
  const geo = transform.toGeo(screenX, screenY);

  if (geo.lat >= DOMAIN.latMin && geo.lat < DOMAIN.latMax && geo.lon >= DOMAIN.lonMin && geo.lon < DOMAIN.lonMax) {
    const latIdx = Math.floor(geo.lat);
    const lonIdx = Math.floor(geo.lon) - DOMAIN.lonMin;
    selectCell(latIdx, lonIdx);
  }
}

// =========================================================================
// Cell Selection & Inspector Rendering
// =========================================================================

async function selectCell(latIdx, lonIdx) {
  const latMin = DOMAIN.latMin + latIdx;
  const lonMin = DOMAIN.lonMin + lonIdx;
  state.pinnedCell = {
    lat_idx: latIdx,
    lon_idx: lonIdx,
    center_lat: latMin + 0.5,
    center_lon: lonMin + 0.5,
  };
  renderMap();
  await inspectCell(latIdx, lonIdx);
}

async function inspectCell(latIdx, lonIdx) {
  const centerLat = DOMAIN.latMin + latIdx + 0.5;
  const centerLon = DOMAIN.lonMin + lonIdx + 0.5;
  const cacheKey = `${state.activeBasin}__${state.activeWindow}__${latIdx}_${lonIdx}`;

  let cellData = null;
  if (state.cellDetailsCache.has(cacheKey)) {
    cellData = state.cellDetailsCache.get(cacheKey);
  } else {
    try {
      const url = new URL('/api/cell', window.location.origin);
      url.searchParams.set('lat', centerLat.toString());
      url.searchParams.set('lon', centerLon.toString());
      url.searchParams.set('basin', state.activeBasin);
      url.searchParams.set('window', state.activeWindow);

      const resp = await fetch(url);
      if (!resp.ok) {
        const errJson = await resp.json();
        throw new Error(errJson.error || 'Cell lookup failed');
      }
      cellData = await resp.json();
      state.cellDetailsCache.set(cacheKey, cellData);
    } catch (err) {
      showAlert(`Error fetching cell climatology: ${err.message}`);
      return;
    }
  }

  activeCellData = cellData;
  renderInspector(cellData);
}

function renderInspector(cell) {
  document.getElementById('inspector-placeholder').style.display = 'none';
  document.getElementById('inspector-content').style.display = 'flex';

  const lat0 = Math.floor(cell.cell.lat_min);
  const lat1 = Math.floor(cell.cell.lat_max);
  const lonMinRaw = Math.floor(cell.cell.lon_min);
  const lon0 = Math.abs(lonMinRaw);
  const lon1 = Math.abs(Math.floor(cell.cell.lon_max));

  document.getElementById('cell-bounds-title').textContent = `${lat0}–${lat1}°N · ${lon0}–${lon1}°W`;
  document.getElementById('cell-region').textContent = getCellRegionLabel(lat0, lonMinRaw, cell.basin);

  renderIntensityTab(cell);
  renderSpeedTab(cell);
  renderDirectionTab(cell);
}

// ---- TAB 1: INTENSITY ----

function renderIntensityTab(cell) {
  const inten = cell.intensity;

  document.getElementById('stat-storm-count').textContent = inten.storm_count;
  document.getElementById('stat-mean-wind').textContent =
    inten.mean_peak_wind_kt !== null ? `${inten.mean_peak_wind_kt.toFixed(1)} kt` : '--';

  if (inten.mean_category_score !== null) {
    const sign = inten.mean_category_score > 0 ? '+' : '';
    document.getElementById('stat-mean-score').textContent = `${sign}${inten.mean_category_score.toFixed(2)}`;
  } else {
    document.getElementById('stat-mean-score').textContent = '--';
  }

  const tbody = document.getElementById('intensity-tbody');
  tbody.innerHTML = '';
  const categories = state.catalog?.categories || ['TD', 'TS', 'C1', 'C2', 'C3', 'C4', 'C5'];

  for (const cat of categories) {
    const meta = CATEGORY_META[cat] || { name: cat, color: '#A1A8B3' };
    const count = inten.exact_counts[cat] ?? 0;
    const pmf = inten.pmf[cat];
    const exceed = inten.exceedance[cat];

    const isZeroExact = count === 0;
    const isZeroCumulative = exceed === null || exceed === undefined || exceed <= 0;

    // Semantic Dimming Fix (PRD 4.5):
    // Dim only Storms and Exactly when count === 0; keep non-zero At Least bright!
    const nameClass = isZeroExact && isZeroCumulative ? 'cell-dimmed' : isZeroExact ? 'cell-secondary' : 'cell-primary';
    const exactClass = isZeroExact ? 'cell-dimmed' : 'cell-secondary';
    const atLeastClass = isZeroCumulative ? 'cell-dimmed' : 'cell-primary';

    const tr = document.createElement('tr');
    const isCatActive =
      state.activeSecondary === cat &&
      (state.activeMetricId.includes('probability') || state.activeMetricId === 'exact_count');
    if (isCatActive) tr.classList.add('row-highlighted');

    tr.innerHTML = `
      <td class="${nameClass}">
        <span class="cat-name-cell">
          <span class="cat-dot" style="background:${meta.color}; opacity:${isZeroExact ? 0.35 : 0.95}"></span>
          <span>${meta.name}</span>
        </span>
      </td>
      <td class="num-col ${exactClass}">${count}</td>
      <td class="num-col ${exactClass}">${formatPercent1(pmf)}</td>
      <td class="num-col ${atLeastClass}">${formatPercent1(exceed)}</td>
    `;
    tbody.appendChild(tr);
  }
}

// ---- TAB 2: SPEED ----

function renderSpeedTab(cell) {
  const spd = cell.motion.speed;

  document.getElementById('speed-hero-median').textContent =
    spd.median_kt !== null ? `${spd.median_kt.toFixed(2)} kt` : '--';

  document.getElementById('speed-hero-iqr').textContent =
    spd.q25_kt !== null && spd.q75_kt !== null
      ? `${spd.q25_kt.toFixed(1)}–${spd.q75_kt.toFixed(1)} kt`
      : '--';

  document.getElementById('speed-hero-mean').textContent =
    spd.mean_kt !== null ? `${spd.mean_kt.toFixed(2)} kt` : '--';

  const segs = spd.contributing_segments ?? 0;
  const hrs = spd.total_storm_hours ?? 0;
  const motionStorms = spd.distinct_storms ?? 0;
  const intenStorms = cell.intensity.storm_count ?? 0;
  const segWord = segs === 1 ? 'segment' : 'segments';
  const stormWord = motionStorms === 1 ? 'storm' : 'storms';
  const intenStormWord = intenStorms === 1 ? 'storm' : 'storms';

  document.getElementById('speed-sample-summary').textContent = `${segs} motion ${segWord} · ${hrs.toFixed(1)} hrs tracked`;
  document.getElementById('speed-info-btn-label').textContent = `Why ${motionStorms} ${stormWord}?`;
  document.getElementById('speed-info-text').textContent =
    `Translation speed includes all ${motionStorms} storm ${motionStorms === 1 ? 'track' : 'tracks'} passing through this cell (${segs} ${segWord}, ${hrs.toFixed(1)} hrs) without filtering by peak intensity category—compared to ${intenStorms} intensity-eligible ${intenStormWord}.`;

  renderSpeedHistogram();
}

function renderSpeedHistogram() {
  if (!activeCellData) return;
  const cell = activeCellData;
  const spd = cell.motion.speed;
  const speedBins = state.catalog?.speed_bins || [
    '0-5', '5-10', '10-15', '15-20', '20-25', '25-30', '30-35', '35-40', '40-45', '45-50', '50-55', '55-60', '60+',
  ];

  const barsContainer = document.getElementById('speed-bars-container');
  const collapseWrapper = document.getElementById('speed-tail-collapse-wrapper');
  const toggleLabel = document.getElementById('toggle-empty-bins-label');
  const tableBody = document.getElementById('speed-table-tbody');

  const binData = speedBins.map((bin) => {
    const hours = spd.histogram_hours[bin] || 0;
    const pmf = spd.histogram_pmf[bin];
    const pct = pmf !== null && pmf !== undefined ? pmf * 100 : 0;
    return {
      bin,
      label: bin.replace('-', '–'),
      hours,
      pct,
      hasPct: pmf !== null && pmf !== undefined,
    };
  });

  const nonEmptyBins = binData.filter((b) => b.hours > 0);
  const emptyCount = binData.length - nonEmptyBins.length;
  const maxPct = Math.max(...binData.map((b) => b.pct), 1);

  if (nonEmptyBins.length === 0) {
    barsContainer.innerHTML = '<div class="empty-state-note">No motion observations recorded in this cell.</div>';
    collapseWrapper.style.display = 'none';
  } else {
    const visibleBins = state.showEmptyBins ? binData : nonEmptyBins;
    barsContainer.innerHTML = visibleBins
      .map((b) => {
        const isZero = b.hours <= 0;
        const barWidth = isZero ? 0 : Math.max(2, (b.pct / maxPct) * 100);
        const isBinActive = state.activeSecondary === b.bin && state.activeMetricId.startsWith('speed_bin');
        return `
          <div class="speed-bar-row tabular-nums ${isBinActive ? 'row-highlighted' : ''}">
            <span class="speed-bin-label ${isZero ? 'dimmed' : ''}">${b.label}</span>
            <div class="speed-bar-track">
              ${isZero ? '' : `<div class="speed-bar-fill" style="width:${barWidth.toFixed(1)}%"></div>`}
            </div>
            <div class="speed-bar-readout">
              <span class="speed-pct ${isZero ? 'dimmed' : ''}">${b.hasPct ? `${b.pct.toFixed(1)}%` : '—'}</span>
              <span class="speed-hrs ${isZero ? 'dimmed' : ''}">${b.hours.toFixed(1)}h</span>
            </div>
          </div>
        `;
      })
      .join('');

    if (emptyCount > 0) {
      const emptyLabels = binData.filter((b) => b.hours <= 0);
      const rangeStr =
        emptyLabels.length > 1
          ? `(${emptyLabels[0].label} to ${emptyLabels[emptyLabels.length - 1].label} kt)`
          : `(${emptyLabels[0].label} kt)`;
      const binWord = emptyCount === 1 ? 'bin' : 'bins';
      collapseWrapper.style.display = 'block';
      toggleLabel.textContent = state.showEmptyBins
        ? `Hide ${emptyCount} empty ${binWord}`
        : `Show ${emptyCount} empty ${binWord} ${rangeStr}`;
    } else {
      collapseWrapper.style.display = 'none';
    }
  }

  tableBody.innerHTML = binData
    .map((b) => {
      const isZero = b.hours <= 0;
      const rowCls = isZero ? 'cell-dimmed' : '';
      return `
        <tr>
          <td class="${isZero ? 'cell-dimmed' : 'cell-primary'}">${b.label} kt</td>
          <td class="num-col ${rowCls}">${b.hours.toFixed(1)}h</td>
          <td class="num-col ${isZero ? 'cell-dimmed' : 'cell-primary'}">${b.hasPct ? `${b.pct.toFixed(1)}%` : '—'}</td>
        </tr>
      `;
    })
    .join('');
}

// ---- TAB 3: DIRECTION & POLAR COMPASS ROSE ----

function renderDirectionTab(cell) {
  const hdg = cell.motion.heading;

  let meanText = '--';
  if (hdg.mean_deg !== null) {
    meanText = getCompassPointLabel(hdg.mean_deg);
  } else if (hdg.valid_storm_hours > 0) {
    meanText = 'Undefined';
  }

  document.getElementById('stat-heading-mean').textContent = meanText;
  document.getElementById('stat-heading-arc').textContent = hdg.arc50 ? `${hdg.arc50.width_deg.toFixed(1)}°` : '--';
  document.getElementById('stat-heading-r').textContent =
    hdg.resultant_length !== null ? hdg.resultant_length.toFixed(3) : '--';

  document.getElementById('stat-heading-endpoints').textContent = hdg.arc50
    ? `${hdg.arc50.start_deg.toFixed(1)}° → ${hdg.arc50.end_deg.toFixed(1)}°`
    : '--';

  drawPolarWindRose(cell);

  const sectors = state.catalog?.compass_sectors || ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  document.getElementById('dir-table-tbody').innerHTML = sectors
    .map((sec) => {
      const pmf = hdg.sector_histogram_pmf[sec];
      const hasVal = pmf !== null && pmf !== undefined;
      const pct = hasVal ? pmf * 100 : 0;
      const isZero = !hasVal || pct <= 0;
      return `
        <tr>
          <td class="${isZero ? 'cell-dimmed' : 'cell-primary'}">${sec}</td>
          <td class="num-col ${isZero ? 'cell-dimmed' : 'cell-secondary'}">${COMPASS_BEARINGS[sec] || ''}</td>
          <td class="num-col ${isZero ? 'cell-dimmed' : 'share-emerald'}">${hasVal ? `${pct.toFixed(1)}%` : '—'}</td>
        </tr>
      `;
    })
    .join('');
}

function drawPolarWindRose(cell) {
  const svg = document.getElementById('wind-rose-svg');
  svg.innerHTML = '';

  const readout = document.getElementById('compass-hover-readout');
  const hdg = cell.motion.heading;
  const hasMotion = cell.motion.available && hdg.valid_storm_hours > 0;
  readout.innerHTML = hasMotion
    ? '<span>Hover a wedge to inspect direction share</span>'
    : '<span>No directional motion data in this cell</span>';

  const cx = 150;
  const cy = 150;
  const maxR = 104;
  const ns = 'http://www.w3.org/2000/svg';

  const g = document.createElementNS(ns, 'g');
  g.setAttribute('transform', `translate(${cx},${cy})`);
  svg.appendChild(g);

  // Concentric reference rings
  [0.33, 0.66, 1.0].forEach((frac) => {
    const circle = document.createElementNS(ns, 'circle');
    circle.setAttribute('r', (maxR * frac).toFixed(1));
    circle.setAttribute('fill', 'none');
    circle.setAttribute('stroke', 'rgba(255, 255, 255, 0.08)');
    if (frac < 1.0) circle.setAttribute('stroke-dasharray', '3 3');
    circle.setAttribute('stroke-width', '1');
    g.appendChild(circle);
  });

  // 8 directional spokes
  for (let deg = 0; deg < 360; deg += 45) {
    const rad = ((deg - 90) * Math.PI) / 180;
    const isCardinal = deg % 90 === 0;
    const rEnd = maxR + (isCardinal ? 6 : 0);
    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', '0');
    line.setAttribute('y1', '0');
    line.setAttribute('x2', (Math.cos(rad) * rEnd).toFixed(1));
    line.setAttribute('y2', (Math.sin(rad) * rEnd).toFixed(1));
    line.setAttribute('stroke', isCardinal ? 'rgba(255, 255, 255, 0.12)' : 'rgba(255, 255, 255, 0.05)');
    line.setAttribute('stroke-width', '1');
    g.appendChild(line);
  }

  // Cardinal labels
  const cardinals = [
    { label: 'N', x: 0, y: -(maxR + 22) },
    { label: 'E', x: maxR + 22, y: 4 },
    { label: 'S', x: 0, y: maxR + 26 },
    { label: 'W', x: -(maxR + 22), y: 4 },
  ];
  for (const c of cardinals) {
    const text = document.createElementNS(ns, 'text');
    text.setAttribute('x', c.x);
    text.setAttribute('y', c.y);
    text.setAttribute('text-anchor', 'middle');
    text.setAttribute('fill', '#E4E4E7');
    text.setAttribute('font-size', '12');
    text.setAttribute('font-weight', '600');
    text.textContent = c.label;
    g.appendChild(text);
  }

  if (!hasMotion) return;

  const sectors = state.catalog?.compass_sectors || ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  const shares = sectors.map((s) => hdg.sector_histogram_pmf[s] || 0);
  const maxShare = Math.max(...shares, 0.01);

  // Emerald radial wedges with subtle 3° gap between sectors
  sectors.forEach((sec, idx) => {
    const centerDeg = idx * 45;
    const share = hdg.sector_histogram_pmf[sec] || 0;
    const hrs = hdg.sector_histogram_hours[sec] || 0;
    const pct = share * 100;
    if (share <= 0) return;

    const r = Math.max(10, (share / maxShare) * (maxR - 4));
    const startRad = ((centerDeg - 21 - 90) * Math.PI) / 180;
    const endRad = ((centerDeg + 21 - 90) * Math.PI) / 180;

    const x1 = r * Math.cos(startRad);
    const y1 = r * Math.sin(startRad);
    const x2 = r * Math.cos(endRad);
    const y2 = r * Math.sin(endRad);

    const isSecActive = state.activeSecondary === sec && state.activeMetricId.startsWith('heading_sector');
    const path = document.createElementNS(ns, 'path');
    path.setAttribute(
      'd',
      `M 0 0 L ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r.toFixed(2)} ${r.toFixed(2)} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)} Z`
    );
    path.setAttribute('fill', isSecActive ? '#FACC15' : '#10B981');
    path.setAttribute('fill-opacity', isSecActive ? '0.85' : '0.72');
    path.setAttribute('stroke', isSecActive ? '#FEF08A' : '#34D399');
    path.setAttribute('stroke-width', '1');
    path.style.cursor = 'pointer';
    path.style.transition = 'fill-opacity 140ms ease-out';

    path.addEventListener('mouseenter', () => {
      path.setAttribute('fill-opacity', '0.95');
      readout.innerHTML =
        `<span class="sector-name">${sec}</span> ` +
        `<span class="sector-bearing">(${COMPASS_BEARINGS[sec]})</span> · ` +
        `<span class="sector-pct">${pct.toFixed(1)}%</span> ` +
        `<span class="sector-bearing">(${hrs.toFixed(1)}h)</span>`;
    });

    path.addEventListener('mouseleave', () => {
      path.setAttribute('fill-opacity', isSecActive ? '0.85' : '0.72');
      readout.innerHTML = '<span>Hover a wedge to inspect direction share</span>';
    });

    g.appendChild(path);
  });

  // Golden-amber 50% Arc Span
  if (hdg.arc50 && hdg.arc50.width_deg > 0) {
    const arcR = maxR + 9;
    const startDeg = hdg.arc50.start_deg;
    const widthDeg = Math.min(359.9, hdg.arc50.width_deg);
    const a1 = ((startDeg - 90) * Math.PI) / 180;
    const a2 = ((startDeg + widthDeg - 90) * Math.PI) / 180;

    const ax1 = arcR * Math.cos(a1);
    const ay1 = arcR * Math.sin(a1);
    const ax2 = arcR * Math.cos(a2);
    const ay2 = arcR * Math.sin(a2);
    const largeArcFlag = widthDeg > 180 ? 1 : 0;

    const arcPath = document.createElementNS(ns, 'path');
    arcPath.setAttribute(
      'd',
      `M ${ax1.toFixed(2)} ${ay1.toFixed(2)} A ${arcR} ${arcR} 0 ${largeArcFlag} 1 ${ax2.toFixed(2)} ${ay2.toFixed(2)}`
    );
    arcPath.setAttribute('fill', 'none');
    arcPath.setAttribute('stroke', '#F59E0B');
    arcPath.setAttribute('stroke-width', '4');
    arcPath.setAttribute('stroke-linecap', 'round');
    arcPath.style.filter = 'drop-shadow(0 0 6px rgba(245, 158, 11, 0.45))';
    g.appendChild(arcPath);
  }
}

// =========================================================================
// Helpers & Clipboard
// =========================================================================

function formatPercent1(v) {
  if (v === null || v === undefined) return '—';
  const pct = v * 100;
  if (pct === 0) return '0.0%';
  if (pct > 0 && pct < 0.05) return '<0.1%';
  return `${pct.toFixed(1)}%`;
}

async function copyCellSummary() {
  if (!activeCellData) return;
  const c = activeCellData;
  const lat0 = Math.floor(c.cell.lat_min);
  const lat1 = Math.floor(c.cell.lat_max);
  const lon0 = Math.abs(Math.floor(c.cell.lon_min));
  const lon1 = Math.abs(Math.floor(c.cell.lon_max));
  const title = `${lat0}–${lat1}°N · ${lon0}–${lon1}°W`;
  const wind = c.intensity.mean_peak_wind_kt !== null ? `${c.intensity.mean_peak_wind_kt.toFixed(1)} kt` : '--';
  const medSpd = c.motion.speed.median_kt !== null ? `${c.motion.speed.median_kt.toFixed(2)} kt` : '--';
  const dir = c.motion.heading.mean_deg !== null ? getCompassPointLabel(c.motion.heading.mean_deg) : '--';

  const summary = `${title} | ${c.intensity.storm_count} eligible storms | Mean Peak Wind: ${wind} | Median Speed: ${medSpd} | Prevailing Direction: ${dir}`;

  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(summary);
    } else {
      fallbackCopy(summary);
    }
    showToast('Copied cell summary to clipboard');
  } catch (_) {
    fallbackCopy(summary);
    showToast('Copied cell summary to clipboard');
  }
}

function fallbackCopy(str) {
  const ta = document.createElement('textarea');
  ta.value = str;
  document.body.appendChild(ta);
  ta.select();
  try {
    document.execCommand('copy');
  } catch (_) {}
  document.body.removeChild(ta);
}

function showToast(msg) {
  const toast = document.getElementById('toast');
  toast.textContent = msg;
  toast.classList.add('show');
  setTimeout(() => {
    toast.classList.remove('show');
  }, 1900);
}

function showAlert(msg) {
  const banner = document.getElementById('alert-banner');
  document.getElementById('alert-message').textContent = msg;
  banner.style.display = 'flex';
}
