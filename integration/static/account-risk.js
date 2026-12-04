const NORMAL_BASELINE = {
  means: [0.12, 0.08, 0.10, 0.03, 0.08, 0.00],
  stds:  [0.10, 0.08, 0.09, 0.04, 0.07, 0.05],
  weights: [1.35, 1.25, 1.20, 1.30, 1.05, 1.80]
};

function extractNormalizedRiskFeatures(params) {
  // 1. 快進快出指數：留存時間越短（對數尺度），異常值越接近 1.0
  const holdRisk = Math.max(0, Math.min(1, 1 - Math.log10(Math.max(1, params.holdMinutes)) / Math.log10(1440)));
  // 2. 進出對象不對稱指數
  const asymRisk = Math.max(0, Math.min(1, (params.asymRatio - 1.2) / 10.0));
  // 3. 休眠突變指數
  const surgeRisk = Math.max(0, Math.min(1, Math.log10(Math.max(1, params.dormantSurge)) / Math.log10(35)));
  // 4. 探針測試與貼上限規避指數
  const structRisk = Math.max(0, Math.min(1, params.structuringPct / 100.0));
  // 5. 深夜異常活躍指數
  const nightRisk = Math.max(0, Math.min(1, params.nightPct / 100.0));
  // 6. 跨行雜湊灰名單命中
  const grayRisk = params.graylist ? 1.0 : 0.0;

  return [
    { name: "快進快出留存速度 (Pass-through Velocity)", rawLabel: `${params.holdMinutes} 分鐘`, val: holdRisk },
    { name: "進出對象不對稱比 (In/Out Asymmetry)", rawLabel: `${params.asymRatio.toFixed(1)} 倍`, val: asymRisk },
    { name: "休眠帳戶活化突變 (Dormant-to-Active)", rawLabel: `${params.dormantSurge.toFixed(1)} x`, val: surgeRisk },
    { name: "探針測試與貼門檻規避 (Structuring)", rawLabel: `${params.structuringPct}%`, val: structRisk },
    { name: "深夜時段異常活躍度 (00:00–05:00)", rawLabel: `${params.nightPct}%`, val: nightRisk },
    { name: "跨行去識別化雜湊灰名單 (Salted Hash)", rawLabel: params.graylist ? "命中預警" : "未命中", val: grayRisk }
  ];
}

function evaluateAccount(params) {
  const features = extractNormalizedRiskFeatures(params);
  // 計算相對於正常帳戶流形的加權重建偏離誤差 (Weighted OOD MSE)
  let weightedSqErr = 0;
  const contributions = features.map((f, i) => {
    const diff = Math.max(0, f.val - NORMAL_BASELINE.means[i]);
    const z = diff / NORMAL_BASELINE.stds[i];
    const err = Math.min(25, (z * z) * 0.12 * NORMAL_BASELINE.weights[i]);
    weightedSqErr += err;
    return { ...f, err };
  });

  const oodMse = weightedSqErr / features.length;
  // 透過 Sigmoid 映射為 0~99 風險評分
  const riskScore = Math.min(99, Math.max(4, Math.round(100 / (1 + Math.exp(-1.45 * (oodMse - 1.35))))));
  return { riskScore, oodMse, contributions };
}
