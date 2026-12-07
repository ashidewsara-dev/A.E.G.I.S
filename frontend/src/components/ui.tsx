const PATHS: Record<string, string> = {
  home: "M3 11 12 3l9 8M5 10v10h5v-6h4v6h5V10",
  chat: "M4 5h16v11H10l-5 4v-4H4zM8 10.5h.01M12 10.5h.01M16 10.5h.01",
  mic: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v4M9 21h6",
  brain: "M12 5a3 3 0 0 0-5.5 1.5A3.5 3.5 0 0 0 5 12a3.5 3.5 0 0 0 2 5.5A3 3 0 0 0 12 19zM12 5a3 3 0 0 1 5.5 1.5A3.5 3.5 0 0 1 19 12a3.5 3.5 0 0 1-2 5.5A3 3 0 0 1 12 19z",
  monitor: "M3 4h18v12H3zM8 20h8M12 16v4M6 12l3-3 3 2 5-4",
  bolt: "M13 2 5 14h6l-1 8 9-13h-6z",
  data: "M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0",
  gear: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
  bell: "M6 17V11a6 6 0 0 1 12 0v6l2 2H4zM10 22h4",
  send: "M3 4 22 12 3 20l3-8zM6 12h9",
  cpu: "M6 6h12v12H6zM10 10h4v4h-4zM9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4",
  ram: "M2 7h20v9H2zM5 10h3v3H5zM11 10h3v3h-3zM17 10h2v3h-2zM5 16v3M10 16v3M15 16v3M19 16v3",
  cloud: "M7 18a5 5 0 0 1 0-10 6 6 0 0 1 11.5 1.5A4.3 4.3 0 0 1 17 18M12 21v-9M9 15l3-3 3 3",
  pulse: "M2 12h5l3-8 4 16 3-8h5",
  stop: "M7 7h10v10H7z",
  apps: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  calendar: "M4 5h16v16H4zM4 10h16M8 3v4M16 3v4M8 14h2M14 14h2M8 17h2",
  code: "M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18",
  calc: "M5 3h14v18H5zM8 6h8v4H8zM8 14h.01M12 14h.01M16 14h.01M8 17.5h.01M12 17.5h.01M16 17.5h.01",
  notes: "M5 3h10l4 4v14H5zM9 10h6M9 14h6M9 18h3",
  pencil: "M4 20l1-5L16 4l4 4L9 19zM14 6l4 4",
  wifi: "M3 9a13 13 0 0 1 18 0M6 12.5a9 9 0 0 1 12 0M9 16a4.5 4.5 0 0 1 6 0M12 19.5h.01",
  sound: "M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11",
  muted: "M4 9h4l5-4v14l-5-4H4zM16 9l5 6M21 9l-5 6",
  battery: "M3 8h16v8H3zM21 11v2M6 11v2M9 11v2M12 11v2",
  user: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21c1-8 15-8 16 0",
  moon: "M7 18a5 5 0 0 1 0-10 6 6 0 0 1 11 2 4 4 0 0 1-1 8zM17 3a4 4 0 0 0 4 5",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2",
};

export function Icon({ name }: { name: string }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Spark({ values }: { values: number[] }) {
  const data = values.length > 1 ? values : [0, 0];
  const points = data.map((v, i) => `${(i / (data.length - 1)) * 200},${34 - Math.min(100, v) * 0.32}`).join(" ");
  return (
    <svg className="spark" viewBox="0 0 200 36" preserveAspectRatio="none" aria-hidden="true">
      <polygon points={`0,36 ${points} 200,36`} />
      <polyline points={points} />
    </svg>
  );
}

type GaugeProps = { icon: string; label: string; value: string; detail?: string; percent: number | null; history: number[]; tone?: string };

export function Gauge({ icon, label, value, detail, percent, history, tone = "" }: GaugeProps) {
  return (
    <div className={`panel gauge ${tone}`}>
      <div className="gauge-top">
        <div className="gauge-ring" style={{ ["--p" as string]: percent ?? 0 }}>
          <Icon name={icon} />
        </div>
        <div>
          <span>{label}</span>
          <strong>{value}</strong>
          {detail && <small>{detail}</small>}
        </div>
      </div>
      <Spark values={history} />
    </div>
  );
}

export function Ring({ label, percent }: { label: string; percent: number | null }) {
  return (
    <div className="ring">
      <div className="gauge-ring" style={{ ["--p" as string]: percent ?? 0 }}>
        <b>{percent === null ? "—" : percent}{percent !== null && <i>%</i>}</b>
      </div>
      <span>{label}</span>
    </div>
  );
}
