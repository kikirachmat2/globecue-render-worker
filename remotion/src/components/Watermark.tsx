import React from "react";
import { FONT_MONO } from "../fonts";

const CATEGORY_ACCENT: Record<string, string> = {
  tech: "#2563EB",
  economy: "#0F766E",
  world: "#DC2626",
  culture: "#9333EA",
  sports: "#D97706",
};

export function getCategoryAccent(category: string): string {
  return CATEGORY_ACCENT[(category || "world").toLowerCase()] || "#2563EB";
}

export const Watermark: React.FC<{ theme: "light" | "dark" }> = ({ theme }) => {
  const isLight = theme === "light";
  return (
    <div
      style={{
        position: "absolute",
        top: 108,
        left: 52,
        zIndex: 40,
        fontFamily: FONT_MONO,
        fontSize: 21,
        fontWeight: 700,
        letterSpacing: 3.2,
        color: isLight ? "rgba(17, 19, 24, 0.72)" : "rgba(255, 255, 255, 0.85)",
        textShadow: isLight ? "none" : "0 2px 10px rgba(0,0,0,0.45)",
      }}
    >
      GLOBECUE
    </div>
  );
};
