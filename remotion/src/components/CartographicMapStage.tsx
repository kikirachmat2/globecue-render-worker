import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from "remotion";
import { BeatItem } from "../types";
import { FONT_MONO, FONT_SERIF } from "../fonts";

function projectLonLat(lon: number, lat: number): { x: number; y: number } {
  const x = ((lon + 180) / 360) * 1000;
  const y = ((90 - lat) / 180) * 500;
  return { x, y };
}

export const CartographicMapStage: React.FC<{ beat: BeatItem }> = ({ beat }) => {
  const frame = useCurrentFrame();
  const dur = Math.max(1, beat.durationInFrames);
  const lon = typeof beat.lon === "number" ? beat.lon : 106.8;
  const lat = typeof beat.lat === "number" ? beat.lat : -6.2;
  const pt = projectLonLat(lon, lat);

  const zoom = interpolate(frame, [0, dur], [1.6, 3.6], {
    easing: Easing.out(Easing.cubic),
    extrapolateRight: "clamp",
  });
  const pulse = (frame % 24) / 24;

  return (
    <AbsoluteFill style={{ backgroundColor: "#F6F3EC", overflow: "hidden" }}>
      {/* Bright Cartographic Grid & Simplified Continents */}
      <svg
        viewBox="0 0 1000 500"
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          width: 2400,
          height: 1200,
          transform: `translate(-50%, -50%) scale(${zoom}) translate(${500 - pt.x}px, ${250 - pt.y}px)`,
        }}
      >
        <rect x="0" y="0" width="1000" height="500" fill="#F6F3EC" />
        {/* Lat/Lon Grid */}
        {[100, 200, 300, 400].map((y) => (
          <line key={`lat-${y}`} x1="0" y1={y} x2="1000" y2={y} stroke="#CBD5E1" strokeWidth="0.8" />
        ))}
        {[200, 400, 600, 800].map((x) => (
          <line key={`lon-${x}`} x1={x} y1="0" x2={x} y2="500" stroke="#CBD5E1" strokeWidth="0.8" />
        ))}

        {/* Simplified Editorial Landmasses */}
        <g fill="#DDE3EA" stroke="#94A3B8" strokeWidth="0.9">
          {/* North America */}
          <path d="M110,65 L270,55 L325,130 L285,195 L220,210 L175,180 L125,130 Z" />
          {/* South America */}
          <path d="M275,245 L350,255 L370,330 L325,430 L285,415 L265,315 Z" />
          {/* Europe */}
          <path d="M465,75 L575,65 L585,140 L515,155 L465,135 Z" />
          {/* Africa */}
          <path d="M465,165 L570,165 L605,245 L560,365 L505,365 L475,250 Z" />
          {/* Asia */}
          <path d="M585,60 L835,70 L870,175 L790,235 L685,225 L600,165 Z" />
          {/* SE Asia & Australia */}
          <path d="M740,245 L820,250 L815,280 L745,275 Z" />
          <path d="M780,315 L885,315 L895,395 L795,400 Z" />
        </g>

        {/* Target Radar Beacon */}
        <circle
          cx={pt.x}
          cy={pt.y}
          r={6 + pulse * 18}
          fill="none"
          stroke="#DC2626"
          strokeWidth="1.5"
          opacity={1 - pulse}
        />
        <circle cx={pt.x} cy={pt.y} r="5.5" fill="#DC2626" />
      </svg>

      {/* Editorial Coordinate & Location Header */}
      <div
        style={{
          position: "absolute",
          top: 230,
          left: 52,
          right: 96,
          backgroundColor: "#FFFFFF",
          borderLeft: "8px solid #DC2626",
          padding: "24px 28px",
          boxShadow: "0 16px 40px rgba(17,19,24,0.12)",
        }}
      >
        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: 20,
            fontWeight: 700,
            color: "#DC2626",
            letterSpacing: 1.8,
            marginBottom: 8,
          }}
        >
          {`${lat.toFixed(2)}°, ${lon.toFixed(2)}°`}
        </div>
        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: 44,
            fontWeight: 800,
            color: "#111318",
            lineHeight: 1.15,
          }}
        >
          {beat.placeLabel || "Global"}
        </div>
      </div>
    </AbsoluteFill>
  );
};
