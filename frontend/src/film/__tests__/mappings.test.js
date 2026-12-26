import { describe, it, expect } from 'vitest';
import {
  latLonToVector,
  classifyCrop,
  rainToParticleCount,
  windToSway,
  humidityToCloudOpacity,
  temperatureToLightWarmth,
  scoreToEmphasis,
  phaseIndexFromStage,
  rootDepthToSceneLength,
  canopyToScale,
  yieldToBundleCount,
  marginToFill,
  riskTone,
  moistureSoilColor,
  parcelPlotSide,
  formatEur,
  formatFxCaption,
  elevationToOffset,
  wettestForecastDay,
  GROWTH_PHASES,
} from '../mappings';

describe('film data mappings: deterministic backend field → visual parameter', () => {
  it('maps WGS84 coordinates onto a sphere vector', () => {
    const [x, y, z] = latLonToVector(0, 0, 3);
    expect(Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(z)).toBe(true);
    expect(Math.hypot(x, y, z)).toBeCloseTo(3, 5);
    const north = latLonToVector(90, 0, 3);
    expect(north[1]).toBeCloseTo(3, 5);
  });

  it('classifies recommendation crop names into supported models', () => {
    expect(classifyCrop('Winter barley')).toBe('barley');
    expect(classifyCrop('Winter rapeseed')).toBe('rapeseed');
    expect(classifyCrop('Colza d\u2019hiver')).toBe('rapeseed');
    expect(classifyCrop('Winter wheat')).toBe('wheat');
    expect(classifyCrop('Upland Rice')).toBe('rice');
    expect(classifyCrop('Unknown legume')).toBe('other');
  });

  it('bounds rain particle counts and scales with rainfall', () => {
    expect(rainToParticleCount(0)).toBeGreaterThanOrEqual(60);
    const light = rainToParticleCount(2);
    const heavy = rainToParticleCount(30);
    expect(heavy).toBeGreaterThan(light);
    expect(rainToParticleCount(9999, { cap: 520 })).toBeLessThanOrEqual(520);
    expect(rainToParticleCount(undefined)).toBeGreaterThan(0);
  });

  it('normalizes wind, humidity and temperature into visual factors', () => {
    expect(windToSway(0)).toBe(0);
    expect(windToSway(40)).toBe(1);
    expect(windToSway(14)).toBeCloseTo(0.5, 1);
    expect(humidityToCloudOpacity(0)).toBeCloseTo(0.18, 5);
    expect(humidityToCloudOpacity(100)).toBeCloseTo(0.72, 5);
    expect(temperatureToLightWarmth(11)).toBe(0);
    expect(temperatureToLightWarmth(30)).toBe(1);
    expect(temperatureToLightWarmth(-5)).toBe(-1);
  });

  it('scores drive emphasis in a stable range', () => {
    expect(scoreToEmphasis(0)).toBeCloseTo(0.55, 5);
    expect(scoreToEmphasis(100)).toBeCloseTo(1, 5);
    expect(scoreToEmphasis(50)).toBeCloseTo(0.775, 5);
  });

  it('maps phenology stages to lifecycle phases and root/canopy scale', () => {
    expect(phaseIndexFromStage('germination')).toBe(1);
    expect(phaseIndexFromStage('vegetative')).toBe(3);
    expect(phaseIndexFromStage('flowering')).toBe(4);
    expect(phaseIndexFromStage('maturity')).toBe(5);
    expect(phaseIndexFromStage('unknown')).toBe(0);
    expect(GROWTH_PHASES).toHaveLength(7);
    expect(rootDepthToSceneLength(0)).toBe(0);
    expect(rootDepthToSceneLength(60)).toBeGreaterThan(0.5);
    expect(canopyToScale(0)).toBeGreaterThan(0.2);
    expect(canopyToScale(1)).toBeGreaterThan(1);
  });

  it('scales economics visuals from yield and margin values', () => {
    expect(yieldToBundleCount(0)).toBeGreaterThanOrEqual(1);
    expect(yieldToBundleCount(12.8, { reference: 6.4, base: 7 })).toBeGreaterThan(yieldToBundleCount(3.2));
    expect(marginToFill(0)).toBe(0);
    expect(marginToFill(99999)).toBe(1);
    expect(riskTone('High')).toBe('red');
    expect(riskTone('Medium')).toBe('amber');
    expect(riskTone('Low')).toBe('green');
  });

  it('preserves units in captions and never fabricates FX for non-REAL status', () => {
    expect(formatEur(1638)).toContain('1,638');
    expect(formatEur(undefined)).toBe('—');
    expect(formatFxCaption(4939.7, 'REAL')).toContain('MGA');
    expect(formatFxCaption(4939.7, 'ESTIMATED')).toBeNull();
    expect(formatFxCaption(null, 'REAL')).toBeNull();
  });

  it('soil moisture returns RGB channels in [0,1] and plot side scales with area', () => {
    const dry = moistureSoilColor(0);
    const wet = moistureSoilColor(1);
    dry.forEach((v) => expect(v).toBeGreaterThan(0));
    wet.forEach((v) => expect(v).toBeLessThanOrEqual(1));
    expect(parcelPlotSide(3.5)).toBeGreaterThan(0);
    expect(parcelPlotSide(7)).toBeGreaterThan(parcelPlotSide(3.5));
    expect(elevationToOffset(290)).toBeGreaterThanOrEqual(0);
  });

  it('picks the wettest forecast day without crashing on empty data', () => {
    const rows = [{ rain_mm: 2 }, { rain_mm: 18 }, { rain_mm: 5 }];
    expect(wettestForecastDay(rows).rain_mm).toBe(18);
    expect(wettestForecastDay([])).toBeNull();
  });
});
