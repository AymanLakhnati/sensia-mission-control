"use client";

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { KpiReport } from "@/lib/types";

// Fixed colour per channel, validated for colour-vision deficiency on the dark surface.
// Signal red is never a series colour: it marks the anomaly only.
export const CHANNELS: Record<string, string> = {
  Organic: "#338ced",
  "Paid social": "#e76624",
  "Google Ads": "#00a888",
  Email: "#d28e05",
  TikTok: "#e24d8b",
};

const INK = "#98a1b3";
const axis = { stroke: INK, fontSize: 11, tickLine: false, axisLine: false } as const;
const tooltip = {
  contentStyle: { background: "#0d0f15", border: "1px solid rgb(255 255 255 / 0.12)", borderRadius: 8, fontSize: 12 },
  itemStyle: { color: "#e8ebf2" },
  labelStyle: { color: INK },
} as const;
const grid = <CartesianGrid stroke="rgb(255 255 255 / 0.06)" vertical={false} />;
const legend = <Legend wrapperStyle={{ fontSize: 11 }} formatter={(v) => <span style={{ color: INK }}>{v}</span>} />;

export const day = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

function Panel({ title, note, children }: { title: string; note?: string; children: React.ReactElement }) {
  return (
    <figure className="glass min-w-0 p-4">
      <figcaption>
        <h2 className="text-sm font-semibold">{title}</h2>
        {note && <p className="text-xs text-muted-foreground">{note}</p>}
      </figcaption>
      <div className="mt-3 h-64">
        <ResponsiveContainer width="100%" height="100%">
          {children}
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function SessionsChart({ report }: { report: KpiReport }) {
  const rows: Record<string, Record<string, number | string>> = {};
  for (const point of report.series) {
    rows[point.date] ??= { date: point.date };
    rows[point.date][point.channel] = point.sessions;
  }
  return (
    <Panel title="Sessions by channel">
      <AreaChart data={Object.values(rows)} margin={{ left: -12, right: 8 }}>
        {grid}
        <XAxis dataKey="date" tickFormatter={day} minTickGap={32} {...axis} />
        <YAxis {...axis} />
        <Tooltip {...tooltip} labelFormatter={(v) => day(String(v))} />
        {legend}
        {Object.entries(CHANNELS).map(([channel, color]) => (
          // The dark stroke leaves a gap between stacked layers.
          <Area key={channel} dataKey={channel} stackId="sessions" fill={color} fillOpacity={0.85} stroke="#0d0f15" strokeWidth={1.5} />
        ))}
      </AreaChart>
    </Panel>
  );
}

export function ConversionsChart({ report }: { report: KpiReport }) {
  const anomalies = report.anomalies.filter((a) => a.channel === "Paid social" && a.metric === "conversions");
  const dates = anomalies.map((a) => a.date).sort();
  const data = report.daily.map((d) => ({
    date: d.date,
    "All channels": d.conversions,
    "Paid social": report.series.find((s) => s.date === d.date && s.channel === "Paid social")?.conversions ?? 0,
  }));
  return (
    <Panel
      title="Conversions"
      note={dates.length ? `Red area: Paid social anomaly, ${day(dates[0])} to ${day(dates[dates.length - 1])}` : undefined}
    >
      <LineChart data={data} margin={{ left: -12, right: 8, top: 16 }}>
        {grid}
        <XAxis dataKey="date" tickFormatter={day} minTickGap={32} {...axis} />
        <YAxis {...axis} />
        <Tooltip {...tooltip} labelFormatter={(v) => day(String(v))} />
        {legend}
        {dates.length > 0 && (
          <ReferenceArea x1={dates[0]} x2={dates[dates.length - 1]} fill="#ff2d55" fillOpacity={0.18} stroke="#ff2d55" strokeOpacity={0.5} />
        )}
        {report.annotations.map((a) => (
          <ReferenceLine key={a.date} x={a.date} stroke="#ff2d55" strokeDasharray="4 3"
            label={{ value: a.label, position: "top", fill: "#e8ebf2", fontSize: 11 }} />
        ))}
        <Line dataKey="All channels" stroke="#e8ebf2" strokeWidth={2} dot={false} />
        <Line dataKey="Paid social" stroke={CHANNELS["Paid social"]} strokeWidth={2} dot={false} />
      </LineChart>
    </Panel>
  );
}

export function CpaChart({ report }: { report: KpiReport }) {
  const data = Object.entries(report.channels)
    .filter(([, c]) => c.cpa_aed !== null)
    .map(([channel, c]) => ({ channel, cpa: c.cpa_aed }));
  return (
    <Panel title="Cost per conversion by channel (AED)" note="Whole period. Organic has no ad spend, so no CPA.">
      <BarChart data={data} margin={{ left: -12, right: 8, top: 16 }}>
        {grid}
        <XAxis dataKey="channel" {...axis} />
        <YAxis {...axis} />
        <Tooltip {...tooltip} cursor={{ fill: "rgb(255 255 255 / 0.04)" }} formatter={(v) => [`AED ${v}`, "CPA"]} />
        <Bar dataKey="cpa" radius={[4, 4, 0, 0]} maxBarSize={48}>
          {data.map((d) => (
            <Cell key={d.channel} fill={CHANNELS[d.channel]} />
          ))}
          <LabelList dataKey="cpa" position="top" fill="#e8ebf2" fontSize={11} />
        </Bar>
      </BarChart>
    </Panel>
  );
}
