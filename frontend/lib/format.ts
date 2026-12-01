export const usd = (value: number) => `$${value.toFixed(value > 0 && value < 0.1 ? 4 : 2)}`;

export const percent = (ratio: number) => `${Math.round(ratio * 100)}%`;
