import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

interface DataCardProps {
  stat: string;
  label: string;
  accent: string;
  is4x5: boolean;
}

export const DataCalloutCard: React.FC<DataCardProps> = ({ stat, label, accent, is4x5 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 130 } });
  const drift = interpolate(frame, [0, Math.max(1, fps * 6)], [1.0, 1.045], {
    extrapolateRight: "clamp",
  });
  const bgX = 50 + Math.sin(frame * 0.06) * 8;
  const scale = interpolate(pop, [0, 1], [0.88, 1]) * drift;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at ${bgX}% 38%, #243554 0%, #111B2E 65%, #0D1526 100%)`,
        justifyContent: "flex-start",
        paddingTop: is4x5 ? 250 : 520,
        paddingLeft: is4x5 ? 64 : 60,
        paddingRight: is4x5 ? 64 : 170,
      }}
    >
      <div
        style={{
          transform: `scale(${scale})`,
          opacity: pop,
          background: "rgba(17, 24, 39, 0.88)",
          border: `2px solid ${accent}`,
          borderRadius: 24,
          padding: "36px 40px",
          boxShadow: "0 24px 60px rgba(0,0,0,0.55)",
        }}
      >
        <div style={{ color: accent, fontSize: 22, fontWeight: 800, letterSpacing: 2, marginBottom: 12 }}>
          KEY DATA
        </div>
        <div style={{ color: "#FFFFFF", fontSize: is4x5 ? 72 : 84, fontWeight: 900, lineHeight: 1.05 }}>
          {stat}
        </div>
        <div style={{ color: "#CBD5E1", fontSize: is4x5 ? 28 : 32, fontWeight: 500, marginTop: 14, lineHeight: 1.35 }}>
          {label}
        </div>
      </div>
    </AbsoluteFill>
  );
};

interface QuoteCardProps {
  quote: string;
  author: string;
  accent: string;
  is4x5: boolean;
}

export const QuoteCard: React.FC<QuoteCardProps> = ({ quote, author, accent, is4x5 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });
  const drift = interpolate(frame, [0, Math.max(1, fps * 6)], [1.0, 1.045], {
    extrapolateRight: "clamp",
  });
  const bgX = 40 + Math.sin(frame * 0.06) * 8;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at ${bgX}% 35%, #243554 0%, #111B2E 65%, #0D1526 100%)`,
        justifyContent: "flex-start",
        paddingTop: is4x5 ? 235 : 500,
        paddingLeft: is4x5 ? 64 : 60,
        paddingRight: is4x5 ? 64 : 170,
      }}
    >
      <div
        style={{
          opacity: pop,
          transform: `translateY(${interpolate(pop, [0, 1], [24, 0])}px) scale(${drift})`,
          borderLeft: `10px solid ${accent}`,
          paddingLeft: 32,
          paddingTop: 12,
          paddingBottom: 12,
        }}
      >
        <div style={{ color: accent, fontSize: 56, fontWeight: 900, lineHeight: 0.8, marginBottom: 12 }}>“</div>
        <div style={{ color: "#FFFFFF", fontSize: is4x5 ? 36 : 42, fontWeight: 700, lineHeight: 1.3 }}>
          {quote}
        </div>
        <div style={{ color: accent, fontSize: 24, fontWeight: 700, marginTop: 18 }}>
          — {author}
        </div>
      </div>
    </AbsoluteFill>
  );
};

interface EditorialKeyPointProps {
  tag: string;
  headline: string;
  body: string;
  accent: string;
  is4x5: boolean;
  durationFrames: number;
}

export const EditorialKeyPointCard: React.FC<EditorialKeyPointProps> = ({
  tag,
  headline,
  body,
  accent,
  is4x5,
  durationFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 15, stiffness: 125 } });
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationFrames)));
  const drift = interpolate(progress, [0, 1], [1.0, 1.045]);
  const bgX = 50 + Math.sin(frame * 0.06) * 8;
  const pillAlpha = 0.78 + 0.22 * Math.sin(frame * 0.2);

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at ${bgX}% 36%, #243554 0%, #111B2E 65%, #0D1526 100%)`,
        justifyContent: "flex-start",
        paddingTop: is4x5 ? 210 : 455,
        paddingLeft: 56,
        paddingRight: is4x5 ? 56 : 165,
      }}
    >
      <div
        style={{
          opacity: pop,
          transform: `translateY(${interpolate(pop, [0, 1], [20, 0])}px) scale(${drift})`,
          background: "rgba(15, 23, 42, 0.92)",
          border: `1.5px solid rgba(255,255,255,0.14)`,
          borderLeft: `8px solid ${accent}`,
          borderRadius: 22,
          padding: "32px 34px",
          boxShadow: "0 24px 60px rgba(0,0,0,0.6)",
        }}
      >
        <div
          style={{
            display: "inline-block",
            backgroundColor: accent,
            color: "#0B0D12",
            fontSize: 18,
            fontWeight: 900,
            letterSpacing: 1.8,
            padding: "6px 14px",
            borderRadius: 8,
            marginBottom: 18,
            opacity: pillAlpha,
          }}
        >
          {(tag || "KEY FACT").toUpperCase()}
        </div>
        <div
          style={{
            color: "#FFFFFF",
            fontSize: is4x5 ? 44 : 50,
            fontWeight: 900,
            lineHeight: 1.15,
            marginBottom: body ? 16 : 0,
          }}
        >
          {headline}
        </div>
        {body ? (
          <div
            style={{
              color: "#CBD5E1",
              fontSize: is4x5 ? 28 : 31,
              fontWeight: 500,
              lineHeight: 1.38,
            }}
          >
            {body}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

interface MapCardProps {
  lat: number;
  lon: number;
  label: string;
  accent: string;
  is4x5: boolean;
}

export const MapCalloutCard: React.FC<MapCardProps> = ({ lat, lon, label, accent, is4x5 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 15, stiffness: 110 } });
  const pulse = 1 + 0.35 * Math.sin(frame * 0.25);

  const px = ((lon + 180) / 360) * 800;
  const py = ((90 - lat) / 180) * 400;

  return (
    <AbsoluteFill
      style={{
        background: "radial-gradient(circle at 50% 40%, #101827 0%, #0B0D12 80%)",
        justifyContent: "flex-start",
        paddingTop: is4x5 ? 230 : 495,
        paddingLeft: is4x5 ? 56 : 56,
        paddingRight: is4x5 ? 56 : 170,
      }}
    >
      <div
        style={{
          opacity: pop,
          background: "rgba(15, 23, 42, 0.9)",
          border: "1px solid rgba(255,255,255,0.14)",
          borderRadius: 22,
          padding: 20,
          overflow: "hidden",
        }}
      >
        <svg viewBox="0 0 800 400" style={{ width: "100%", height: "auto", display: "block" }}>
          <rect width="800" height="400" fill="#0F172A" rx="12" />
          {[100, 200, 300].map((y) => (
            <line key={y} x1="0" y1={y} x2="800" y2={y} stroke="rgba(148,163,184,0.10)" strokeWidth="1" />
          ))}
          {[160, 320, 480, 640].map((x) => (
            <line key={x} x1={x} y1="0" x2={x} y2="400" stroke="rgba(148,163,184,0.10)" strokeWidth="1" />
          ))}
          <g fill="#1E293B" stroke="#334155" strokeWidth="1.5">
            <path d="M85,75 L185,60 L235,95 L210,145 L165,175 L130,155 L95,120 Z" />
            <path d="M180,195 L235,205 L255,255 L225,335 L190,320 L175,245 Z" />
            <path d="M365,72 L445,65 L455,115 L410,135 L370,120 Z" />
            <path d="M365,148 L445,145 L475,205 L445,295 L395,285 L360,210 Z" />
            <path d="M455,68 L635,62 L685,115 L650,185 L560,205 L485,165 L455,125 Z" />
            <path d="M615,245 L695,245 L710,305 L645,315 L610,280 Z" />
          </g>
          <circle cx={px} cy={py} r={22 * pulse} fill={accent} opacity={0.22} />
          <circle cx={px} cy={py} r={9} fill={accent} />
          <rect x={Math.min(560, Math.max(16, px + 14))} y={Math.max(18, py - 34)} width={Math.min(220, label.length * 13 + 24)} height={30} rx={6} fill="rgba(11,13,18,0.88)" stroke={accent} strokeWidth={1.2} />
          <text x={Math.min(572, Math.max(28, px + 26))} y={Math.max(38, py - 14)} fill="#FFFFFF" fontSize="16" fontWeight="800">
            {label}
          </text>
        </svg>
      </div>
    </AbsoluteFill>
  );
};
