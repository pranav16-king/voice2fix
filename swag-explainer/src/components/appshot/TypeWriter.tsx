import React from "react";
import { interpolate, useCurrentFrame } from "remotion";

export interface TypeWriterProps {
  text: string;
  startFrame: number;
  charsPerFrame?: number;
  className?: string;
  style?: React.CSSProperties;
  cursor?: boolean;
  cursorColor?: string;
}

export const TypeWriter: React.FC<TypeWriterProps> = ({
  text,
  startFrame,
  charsPerFrame = 2,
  className,
  style,
  cursor = true,
  cursorColor = "#2563EB",
}) => {
  const frame = useCurrentFrame();

  const totalFrames = Math.max(1, Math.ceil(text.length / charsPerFrame));
  const charsToShow = Math.floor(
    interpolate(frame, [startFrame, startFrame + totalFrames], [0, text.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    })
  );

  const visibleText = text.slice(0, charsToShow);
  const isTyping = frame >= startFrame && charsToShow < text.length;

  return (
    <span className={className} style={style}>
      {visibleText}
      {cursor && isTyping && (
        <span
          className="inline-block w-[2px] align-middle"
          style={{
            height: "1.1em",
            background: cursorColor,
            opacity: Math.sin(frame * 0.4) > 0 ? 1 : 0,
            marginLeft: 2,
          }}
        />
      )}
    </span>
  );
};
