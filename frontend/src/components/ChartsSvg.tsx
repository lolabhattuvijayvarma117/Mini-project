import { ChartData } from "../api/client";

const SIGNS = [
  "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
  "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
];
const SIGN_ABBR = ["Ar", "Ta", "Ge", "Cn", "Le", "Vi", "Li", "Sc", "Sg", "Cp", "Aq", "Pi"];
const PLANET_ABBR: Record<string, string> = {
  Sun: "Su", Moon: "Mo", Mars: "Ma", Mercury: "Me", Jupiter: "Ju",
  Venus: "Ve", Saturn: "Sa", Rahu: "Ra", Ketu: "Ke",
};
const PLANET_FILL: Record<string, string> = {
  Sun: "var(--primary)",
  Moon: "var(--surface)",
  Mars: "var(--bar-love)",
  Mercury: "var(--bar-energy)",
  Jupiter: "var(--bar-career)",
  Venus: "var(--bar-money)",
  Saturn: "var(--border)",
  Rahu: "var(--outline-green)",
  Ketu: "var(--background-to)",
};

export function ZodiacWheelSvg({ chart }: { chart: ChartData }) {
  const size = 420;
  const cx = size / 2;
  const cy = size / 2;
  const rOut = size / 2 - 6;
  const rIn = size / 2 - 70;
  const rText = size / 2 - 38;
  const rPlanet = size / 2 - 102;
  const asc = SIGNS.indexOf(chart.lagna) * 30 + chart.lagna_degree;

  const pt = (lon: number, r: number) => {
    const a = ((180 + (lon - asc)) * Math.PI) / 180;
    return [cx + r * Math.cos(a), cy - r * Math.sin(a)] as const;
  };

  const placed: { lon: number; r: number }[] = [];
  const ascPt = pt(asc, rOut + 2);

  return (
    <svg
      viewBox={`0 0 ${size} ${size}`}
      style={{ width: "100%", height: "auto", maxWidth: "100%", display: "block" }}
      role="img"
      aria-label="Sidereal zodiac wheel"
    >
      <circle cx={cx} cy={cy} r={rOut} fill="var(--surface)" stroke="var(--accent)" strokeWidth={2} />
      <circle cx={cx} cy={cy} r={rIn} fill="var(--background-from)" stroke="var(--border)" strokeWidth={1.5} />
      {SIGN_ABBR.map((abbr, k) => {
        const [x1, y1] = pt(k * 30, rOut);
        const [x2, y2] = pt(k * 30, rIn);
        const [tx, ty] = pt(k * 30 + 15, rText);
        return (
          <g key={abbr}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--border)" strokeWidth={1} />
            <text
              x={tx}
              y={ty}
              fontSize={15}
              fontWeight={600}
              textAnchor="middle"
              dominantBaseline="middle"
              fill="var(--text)"
            >
              {abbr}
            </text>
          </g>
        );
      })}
      <text x={ascPt[0] - 6} y={ascPt[1] + 4} fontSize={12} fontWeight={700} textAnchor="end" fill="var(--text)">
        ASC
      </text>
      {chart.planets.map((p) => {
        let r = rPlanet;
        let lon = p.longitude;
        for (let attempt = 0; attempt < 4; attempt++) {
          const collides = placed.some((prev) => {
            const ang = Math.abs((((lon - prev.lon + 180) % 360) + 360) % 360 - 180);
            return ang < 16 && Math.abs(r - prev.r) < 27;
          });
          if (!collides) break;
          if (r > 54) {
            r -= 28;
          } else {
            lon = (lon + 12) % 360;
          }
        }
        placed.push({ lon, r });
        const [px, py] = pt(lon, r);
        const fill = PLANET_FILL[p.planet] || "var(--surface)";
        const abbr = PLANET_ABBR[p.planet] || p.planet.slice(0, 2);
        return (
          <g key={p.planet}>
            <circle cx={px} cy={py} r={13} fill={fill} stroke="var(--text)" strokeWidth={1.2} />
            <text x={px} y={py + 4} fontSize={11} fontWeight={700} textAnchor="middle" fill="var(--text)">
              {abbr}
            </text>
          </g>
        );
      })}
      <circle cx={cx} cy={cy} r={4} fill="var(--accent)" />
    </svg>
  );
}

export function NorthIndianSvg({ chart }: { chart: ChartData }) {
  const size = 420;
  const pad = 12;
  const w = size - 2 * pad;
  const mid = size / 2;
  const x0 = pad;
  const y0 = pad;
  const x1 = size - pad;
  const y1 = size - pad;
  const lagnaIdx = SIGNS.indexOf(chart.lagna);

  const centers: Record<number, [number, number]> = {
    1: [mid, y0 + w * 0.25],
    2: [x0 + w * 0.25, y0 + w * 0.11],
    3: [x0 + w * 0.11, y0 + w * 0.25],
    4: [x0 + w * 0.25, mid],
    5: [x0 + w * 0.11, y1 - w * 0.25],
    6: [x0 + w * 0.25, y1 - w * 0.11],
    7: [mid, y1 - w * 0.25],
    8: [x1 - w * 0.25, y1 - w * 0.11],
    9: [x1 - w * 0.11, y1 - w * 0.25],
    10: [x1 - w * 0.25, mid],
    11: [x1 - w * 0.11, y0 + w * 0.25],
    12: [x1 - w * 0.25, y0 + w * 0.11],
  };

  const byHouse: Record<number, string[]> = {};
  for (let h = 1; h <= 12; h++) byHouse[h] = [];
  for (const p of chart.planets) {
    byHouse[p.house].push(PLANET_ABBR[p.planet] || p.planet.slice(0, 2));
  }

  return (
    <svg
      viewBox={`0 0 ${size} ${size}`}
      style={{ width: "100%", height: "auto", maxWidth: "100%", display: "block" }}
      role="img"
      aria-label="North Indian diamond chart"
    >
      <rect x={x0} y={y0} width={w} height={w} rx={8} fill="var(--surface)" stroke="var(--accent)" strokeWidth={2} />
      <line x1={x0} y1={y0} x2={x1} y2={y1} stroke="var(--border)" strokeWidth={1.5} />
      <line x1={x1} y1={y0} x2={x0} y2={y1} stroke="var(--border)" strokeWidth={1.5} />
      <polygon points={`${mid},${y0} ${x1},${mid} ${mid},${y1} ${x0},${mid}`} fill="none" stroke="var(--accent)" strokeWidth={1.5} />
      {Object.entries(centers).map(([hStr, [cx, cy]]) => {
        const h = Number(hStr);
        const sIdx = (lagnaIdx + h - 1) % 12;
        const label = `${sIdx + 1} ${SIGN_ABBR[sIdx]}${h === 1 ? " · ASC" : ""}`;
        const plist = byHouse[h];
        const line1 = plist.slice(0, 3).join(" ");
        const line2 = plist.slice(3).join(" ");
        return (
          <g key={h}>
            <text
              x={cx}
              y={cy - 12}
              fontSize={11}
              fontWeight={700}
              textAnchor="middle"
              fill={h === 1 ? "var(--text)" : "var(--text-muted)"}
            >
              {label}
            </text>
            {line1 && (
              <text x={cx} y={cy + 6} fontSize={12} fontWeight={700} textAnchor="middle" fill="var(--text)">
                {line1}
              </text>
            )}
            {line2 && (
              <text x={cx} y={cy + 21} fontSize={12} fontWeight={700} textAnchor="middle" fill="var(--text)">
                {line2}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

/** Original geometric SVG glyphs for all 12 Raashis (zodiac signs). */
export function RaashiGlyph({ sign, size = 34 }: { sign: string; size?: number }) {
  const paths: Record<string, string> = {
    Aries: "M12 28 V14 C12 9 7 7 6 12 M12 14 C12 9 17 7 18 12",
    Taurus: "M7 7 C7 11 17 11 17 7 M12 11 A6 6 0 1 0 12.1 11 Z",
    Gemini: "M7 6 H17 M7 18 H17 M9.5 6 V18 M14.5 6 V18",
    Cancer: "M5 10 A3 3 0 1 1 11 10 A3 3 0 1 1 5 10 M11 9 C15 7 18 9 19 12 M19 15 A3 3 0 1 1 13 15 A3 3 0 1 1 19 15 M13 16 C9 18 6 16 5 13",
    Leo: "M7 14 A3 3 0 1 1 11 11 C13 8 17 9 17 14 C17 17 14 19 16 20",
    Virgo: "M6 7 V17 M6 10 C8 7 10 8 10 11 V17 M10 10 C12 7 14 8 14 11 V17 C14 19 17 19 19 15 M14 13 C17 11 19 14 16 18",
    Libra: "M5 17 H19 M5 13 H9 A3.5 3.5 0 1 1 15 13 H19",
    Scorpio: "M6 7 V16 M6 10 C8 7 10 8 10 11 V16 M10 10 C12 7 14 8 14 11 V16 C14 18 16 18 18 16 L19 18",
    Sagittarius: "M6 18 L18 6 M12 6 H18 V12 M9 11 L13 15",
    Capricorn: "M6 7 L10 17 L14 9 C16 9 18 11 18 14 C18 17 15 19 13 17",
    Aquarius: "M5 10 L8 7 L11 10 L14 7 L17 10 L19 8 M5 16 L8 13 L11 16 L14 13 L17 16 L19 14",
    Pisces: "M7 6 C10 10 10 14 7 18 M17 6 C14 10 14 14 17 18 M5 12 H19",
  };
  const d = paths[sign] || "M12 6 L16 12 L12 18 L8 12 Z";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={d} />
    </svg>
  );
}
