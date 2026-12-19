"use client";

import { useEffect, useState } from "react";

import { getColorBarClass } from "@/components/ColorBadge";
import { cn } from "@/lib/utils";
import type { ParsedCardDTO } from "@/types/deck";

interface CardThumbnailProps {
  card: ParsedCardDTO;
  imageUrl: string | null;
  className?: string;
}

export function CardThumbnail({
  card,
  imageUrl,
  className,
}: CardThumbnailProps) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setLoaded(false);
    setFailed(false);
  }, [imageUrl]);

  const showFallback = !imageUrl || failed;
  const primaryColors = card.colors.length > 0 ? card.colors.slice(0, 2) : [];

  return (
    <div
      className={cn(
        "relative aspect-[63/88] w-full overflow-hidden rounded-md border border-border bg-surface-elevated shrink-0 select-none",
        className,
      )}
    >
      {showFallback ? (
        <div
          className="flex h-full w-full flex-col justify-between p-1.5 text-left"
          role="img"
          aria-label={`${card.name} (${card.card_id})`}
        >
          <div>
            <div className="mb-1.5 flex h-1.5 w-full overflow-hidden rounded-full bg-zinc-700">
              {primaryColors.length === 0 ? (
                <div className="h-full w-full bg-zinc-500" />
              ) : (
                primaryColors.map((color) => (
                  <div
                    key={color}
                    className={cn("h-full flex-1", getColorBarClass(color))}
                  />
                ))
              )}
            </div>
            <p className="font-mono text-[10px] font-semibold tracking-tight text-muted-foreground">
              {card.card_id}
            </p>
            <p className="mt-0.5 line-clamp-3 text-[11px] font-semibold leading-tight text-foreground">
              {card.name}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-x-1 gap-y-0.5 border-t border-border/80 pt-1 text-[10px] tabular-nums text-muted-foreground">
            <span>
              {card.category.toLowerCase() === "leader"
                ? `L ${card.life ?? "-"}`
                : `C ${card.cost ?? "-"}`}
            </span>
            <span className="text-right">
              {card.power !== null ? card.power : "-"}
            </span>
            <span className="col-span-2 text-[9px] text-muted-foreground/80">
              {card.counter !== null ? `+${card.counter} CTR` : card.category}
            </span>
          </div>
        </div>
      ) : (
        <>
          {!loaded && (
            <div
              className="absolute inset-0 animate-pulse bg-surface-elevated"
              aria-hidden="true"
            />
          )}
          <img
            src={imageUrl}
            alt={`${card.name} (${card.card_id})`}
            loading="lazy"
            referrerPolicy="no-referrer"
            onLoad={() => setLoaded(true)}
            onError={() => {
              setFailed(true);
              setLoaded(true);
            }}
            className={cn(
              "h-full w-full object-cover transition-opacity duration-150",
              loaded ? "opacity-100" : "opacity-0",
            )}
          />
        </>
      )}
    </div>
  );
}
