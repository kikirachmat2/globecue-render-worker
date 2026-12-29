import React from "react";
import { FONT_DISPLAY } from "../fonts";

export const GlobeCueLogo: React.FC = () => {
  return (
    <div
      style={{
        position: "absolute",
        top: 288,
        left: 64,
        zIndex: 40,
        filter: "drop-shadow(0 3px 12px rgba(0, 0, 0, 0.55))",
      }}
    >
      <svg width="265" height="54" viewBox="0 0 640 128" fill="none">
        <g transform="translate(8, 16) scale(0.1875)">
          <path
            d="M 358 172 A 132 132 0 1 0 388 256 L 262 256"
            stroke="#FFFFFF"
            strokeWidth="46"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
          <circle cx="366" cy="154" r="34" fill="#FACC15" />
        </g>
        <text
          x="126"
          y="86"
          fill="#FFFFFF"
          fontFamily={FONT_DISPLAY}
          fontSize="68"
          fontWeight="700"
          letterSpacing="-2.5"
        >
          GLOBECUE
          <tspan fill="#FACC15">.</tspan>
        </text>
      </svg>
    </div>
  );
};
