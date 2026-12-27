// ============================================================================
// Google Earth Engine Script: Indore District Agricultural -> Built-Up Dataset
// Target CSV: indore_diversion_raw.csv (export to Google Drive)
//
// Paste into https://code.earthengine.google.com/ (free for academic/research).
// Verified datasets (Dec 2026):
//   - GOOGLE/DYNAMICWORLD/V1          (10m; crops=4, built=6; probability bands)
//   - COPERNICUS/S2_SR_HARMONIZED     (10m; cloud mask via SCL, NOT QA60*)
//   - USGS/SRTMGL1_003                (30m; band: elevation -> slope_deg)
//   - UCSB-CHC/CHIRPS/V3/DAILY_SAT    (CHIRPS v3; v2 ends after Dec 2026)
//
// * Note: QA60 in S2_SR_HARMONIZED was masked out from 2022-01-25 to 2024-02-28.
//   Using SCL (Scene Classification Layer) avoids missing masks during 2022-2024.
// ============================================================================

// Indore District bounding box [west, south, east, north]
var indoreBbox = ee.Geometry.Rectangle([75.65, 22.50, 76.10, 22.95]);
Map.centerObject(indoreBbox, 10);

// ---- 1. Dynamic World V1: 2020 crops (4) vs 2025 built (6) ----------------
// Require median class probability >= 0.50 to avoid noisy transition pixels.
function getDwConfidentLabel(startDate, endDate, targetBand) {
  var dw = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')
    .filterBounds(indoreBbox)
    .filterDate(startDate, endDate);
  var modeLabel = dw.select('label').reduce(ee.Reducer.mode());
  var targetProb = dw.select(targetBand).median();
  return {
    label: modeLabel.rename('dw_label'),
    prob: targetProb.rename('dw_prob_' + targetBand)
  };
}

var dw2020Crops = getDwConfidentLabel('2020-01-01', '2020-12-31', 'crops');
var dw2025Built = getDwConfidentLabel('2025-01-01', '2025-12-31', 'built');
var dw2025Crops = getDwConfidentLabel('2025-01-01', '2025-12-31', 'crops');

// Class 1 (diverted): confident crops in 2020 -> confident built-up in 2025
var isAg2020 = dw2020Crops.label.eq(4).and(dw2020Crops.prob.gte(0.50));
var isBuilt2025 = dw2025Built.label.eq(6).and(dw2025Built.prob.gte(0.50));
var isStillAg2025 = dw2025Crops.label.eq(4).and(dw2025Crops.prob.gte(0.50));

var divertedMask = isAg2020.and(isBuilt2025);
var stableAgMask = isAg2020.and(isStillAg2025);

// Combined label image: 1 = diverted, 0 = stable agriculture; others masked
var divertedLabel = ee.Image(0)
  .where(divertedMask, 1)
  .updateMask(divertedMask.or(stableAgMask))
  .rename('diverted_label')
  .toInt();

// ---- 2. Sentinel-2 L2A (Harmonized) NDVI 2020 vs 2025 using SCL mask ------
// Keep SCL classes 4 (vegetation) and 5 (not vegetated) for clear land pixels.
function maskS2ByScl(img) {
  var scl = img.select('SCL');
  var clearLand = scl.eq(4).or(scl.eq(5));
  var sr = img.select(['B4', 'B8']).multiply(0.0001);
  var ndvi = sr.normalizedDifference(['B8', 'B4']).rename('ndvi');
  return ndvi.updateMask(clearLand);
}

// Use Jan-Apr & Oct-Dec (Rabi + post-monsoon) for lower cloud cover & strong crop signal
var ndvi2020 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(indoreBbox)
  .filterDate('2020-01-01', '2020-04-30')
  .merge(
    ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
      .filterBounds(indoreBbox)
      .filterDate('2020-10-01', '2020-12-31')
  )
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 35))
  .map(maskS2ByScl)
  .median()
  .rename('ndvi_2020');

var ndvi2025 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(indoreBbox)
  .filterDate('2025-01-01', '2025-04-30')
  .merge(
    ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
      .filterBounds(indoreBbox)
      .filterDate('2025-10-01', '2025-12-31')
  )
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 35))
  .map(maskS2ByScl)
  .median()
  .rename('ndvi_2025');

// Positive values indicate vegetation loss / degradation
var ndviDegradation = ndvi2020.subtract(ndvi2025).rename('ndvi_degradation');

// ---- 3. SRTM 30m Elevation & Slope ----------------------------------------
var elevation = ee.Image('USGS/SRTMGL1_003').select('elevation').rename('elevation_m');
var slopeDeg = ee.Terrain.slope(elevation).rename('slope_deg');

// ---- 4. CHIRPS v3 Daily Rainfall Anomaly (2025 vs 2015-2024 annual mean) --
var chirps = ee.ImageCollection('UCSB-CHC/CHIRPS/V3/DAILY_SAT')
  .filterBounds(indoreBbox)
  .select('precipitation');

var rain2025 = chirps.filterDate('2025-01-01', '2025-12-31').sum().rename('rainfall_2025_mm');
var rainBaseline = chirps.filterDate('2015-01-01', '2024-12-31').sum().divide(10.0).rename('rainfall_baseline_mm');
var rainAnomaly = rain2025.subtract(rainBaseline).rename('rainfall_anomaly_mm');

// ---- 5. Stack features & stratified sample --------------------------------
var coordsImg = ee.Image.pixelLonLat().rename(['lon', 'lat']);
var stack = ee.Image.cat([
  coordsImg,
  divertedLabel,
  dw2020Crops.prob.rename('dw_crops_prob_2020'),
  dw2025Built.prob.rename('dw_built_prob_2025'),
  ndvi2020,
  ndvi2025,
  ndviDegradation,
  elevation,
  slopeDeg,
  rain2025,
  rainBaseline,
  rainAnomaly
]);

var samples = stack.stratifiedSample({
  numPoints: 1000,
  classBand: 'diverted_label',
  region: indoreBbox,
  scale: 10,
  seed: 42,
  geometries: false,
  dropNulls: true
});

print('Sampled feature count (target <= 2000):', samples.size());
print('Preview first 5 rows:', samples.limit(5));

// ---- 6. Visualize on Map --------------------------------------------------
Map.addLayer(ndviDegradation.clip(indoreBbox), {min: -0.2, max: 0.4, palette: ['green', 'white', 'red']}, 'NDVI Degradation 2020->2025');
Map.addLayer(divertedLabel.clip(indoreBbox), {min: 0, max: 1, palette: ['#22c55e', '#ef4444']}, 'Diverted (Red) vs Stable Ag (Green)');

// ---- 7. Export CSV to Google Drive ----------------------------------------
Export.table.toDrive({
  collection: samples,
  description: 'indore_diversion_raw_export',
  folder: 'land-gov-exports',
  fileNamePrefix: 'indore_diversion_raw',
  fileFormat: 'CSV',
  selectors: [
    'lon', 'lat', 'diverted_label',
    'dw_crops_prob_2020', 'dw_built_prob_2025',
    'ndvi_2020', 'ndvi_2025', 'ndvi_degradation',
    'elevation_m', 'slope_deg',
    'rainfall_2025_mm', 'rainfall_baseline_mm', 'rainfall_anomaly_mm'
  ]
});
