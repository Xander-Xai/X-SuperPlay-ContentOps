export function flowPhaseAt(frame: number, frames: number, weights: number[]) {
  const total = weights.reduce((a, b) => a + b, 0);
  const span = Math.max(1, Math.floor(frames * 0.82));
  const pos = Math.max(0, Math.min(1, frame / span)) * total;
  let before = 0;
  for (let i = 0; i < weights.length; i++) {
    const end = before + weights[i];
    if (pos < end || i === weights.length - 1) {
      return { index: i, local: Math.max(0, Math.min(1, (pos - before) / weights[i])) };
    }
    before = end;
  }
  return { index: weights.length - 1, local: 1 };
}

