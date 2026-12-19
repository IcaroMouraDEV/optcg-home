import { cn } from "@/lib/utils";

interface ColorTokenStyle {
  solidBg: string;
  solidText: string;
  softBg: string;
  softText: string;
  border: string;
  barBg: string;
  abbrev: string;
}

const COLOR_STYLES: Record<string, ColorTokenStyle> = {
  Red: {
    solidBg: "bg-[#EF4444]",
    solidText: "text-white",
    softBg: "bg-red-500/15",
    softText: "text-red-300",
    border: "border-red-400/50",
    barBg: "bg-[#EF4444]",
    abbrev: "R",
  },
  Green: {
    solidBg: "bg-[#22C55E]",
    solidText: "text-[#052E16]",
    softBg: "bg-green-500/15",
    softText: "text-green-300",
    border: "border-green-400/50",
    barBg: "bg-[#22C55E]",
    abbrev: "G",
  },
  Blue: {
    solidBg: "bg-[#3B82F6]",
    solidText: "text-white",
    softBg: "bg-blue-500/15",
    softText: "text-blue-300",
    border: "border-blue-400/50",
    barBg: "bg-[#3B82F6]",
    abbrev: "U",
  },
  Purple: {
    solidBg: "bg-[#A855F7]",
    solidText: "text-white",
    softBg: "bg-purple-500/15",
    softText: "text-purple-300",
    border: "border-purple-400/50",
    barBg: "bg-[#A855F7]",
    abbrev: "P",
  },
  Black: {
    solidBg: "bg-[#27272A]",
    solidText: "text-zinc-100",
    softBg: "bg-zinc-800",
    softText: "text-zinc-200",
    border: "border-zinc-400",
    barBg: "bg-zinc-600",
    abbrev: "B",
  },
  Yellow: {
    solidBg: "bg-[#EAB308]",
    solidText: "text-[#18181B]",
    softBg: "bg-yellow-500/15",
    softText: "text-yellow-300",
    border: "border-yellow-300/50",
    barBg: "bg-[#EAB308]",
    abbrev: "Y",
  },
};

const FALLBACK_STYLE: ColorTokenStyle = {
  solidBg: "bg-zinc-700",
  solidText: "text-zinc-100",
  softBg: "bg-zinc-700/30",
  softText: "text-zinc-300",
  border: "border-zinc-500",
  barBg: "bg-zinc-500",
  abbrev: "?",
};

export function getColorBarClass(color: string): string {
  return (COLOR_STYLES[color] ?? FALLBACK_STYLE).barBg;
}

interface ColorBadgeProps {
  colors: string[];
  className?: string;
}

export function ColorBadge({ colors, className }: ColorBadgeProps) {
  if (colors.length === 0) {
    return (
      <span
        className={cn(
          "inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-semibold leading-none",
          FALLBACK_STYLE.softBg,
          FALLBACK_STYLE.softText,
          FALLBACK_STYLE.border,
          className,
        )}
      >
        Colorless
      </span>
    );
  }

  if (colors.length === 1) {
    const color = colors[0];
    const style = COLOR_STYLES[color] ?? FALLBACK_STYLE;
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-semibold leading-none",
          color === "Black"
            ? "border border-zinc-400 bg-zinc-800 text-zinc-200"
            : cn(style.solidBg, style.solidText, "border-transparent"),
          className,
        )}
        title={color}
      >
        <span>{color}</span>
      </span>
    );
  }

  // Dual-color (or multi-color) crisp 50/50 split pill — never blended into a gradient.
  const first = colors[0];
  const second = colors[1];
  const firstStyle = COLOR_STYLES[first] ?? FALLBACK_STYLE;
  const secondStyle = COLOR_STYLES[second] ?? FALLBACK_STYLE;
  const hasBlack = first === "Black" || second === "Black";

  return (
    <span
      className={cn(
        "inline-flex overflow-hidden rounded border text-[11px] font-semibold leading-none",
        hasBlack ? "border-zinc-400" : "border-border",
        className,
      )}
      title={colors.join(" / ")}
      aria-label={`Colors: ${colors.join(" and ")}`}
    >
      <span
        className={cn(
          "px-1.5 py-0.5",
          firstStyle.solidBg,
          firstStyle.solidText,
        )}
      >
        {first}
      </span>
      <span
        className={cn(
          "px-1.5 py-0.5",
          secondStyle.solidBg,
          secondStyle.solidText,
          first === "Black" || second === "Black"
            ? "border-l border-zinc-400/70"
            : "border-l border-black/20",
        )}
      >
        {second}
      </span>
    </span>
  );
}
