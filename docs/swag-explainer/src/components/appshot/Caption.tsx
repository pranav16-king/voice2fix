import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface CaptionProps {
  text: string;
  delay?: number;
  fontSize?: number;
  maxWidth?: number;
  variant?: "dark" | "light";
  bottomOffset?: number;
  className?: string;
}

export const Caption: React.FC<CaptionProps> = ({
  text,
  delay = 0,
  fontSize = 38,
  maxWidth = 1200,
  variant = "dark",
  bottomOffset = 48,
  className,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const containerEnter = spring({
    frame,
    fps,
    delay,
    config: { mass: 0.8, damping: 14, stiffness: 100 },
  });

  const words = text.split(" ");
  const isLight = variant === "light";

  return (
    <div
      className={`pointer-events-none absolute left-0 right-0 z-50 flex justify-center ${className ?? ""}`}
      style={{
        bottom: bottomOffset,
        opacity: containerEnter,
        transform: `translateY(${(1 - containerEnter) * 15}px)`,
      }}
    >
      <div
        className="rounded-2xl px-8 py-4 shadow-lg"
        style={{
          background: isLight
            ? "rgba(255, 255, 255, 0.92)"
            : "rgba(15, 23, 42, 0.88)",
          backdropFilter: "blur(16px)",
          WebkitBackdropFilter: "blur(16px)",
          border: isLight
            ? "1px solid rgba(15, 23, 42, 0.1)"
            : "1px solid rgba(255, 255, 255, 0.12)",
          maxWidth,
        }}
      >
        <p
          className="m-0 text-center font-semibold leading-tight"
          style={{
            fontSize,
            color: isLight ? "#0F172A" : "#FFFFFF",
            fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
          }}
        >
          {words.map((word, i) => {
            const wordEnter = spring({
              frame,
              fps,
              delay: delay + 2 + i * 1.5,
              config: { mass: 0.3, damping: 12, stiffness: 150 },
            });

            return (
              <span
                key={i}
                className="inline-block"
                style={{
                  opacity: wordEnter,
                  transform: `translateY(${(1 - wordEnter) * 8}px)`,
                  marginRight: i < words.length - 1 ? "0.28em" : 0,
                }}
              >
                {word}
              </span>
            );
          })}
        </p>
      </div>
    </div>
  );
};
