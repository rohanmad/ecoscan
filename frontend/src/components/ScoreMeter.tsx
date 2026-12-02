type Props = {
  score: number | null;
  compareTo?: number | null;
  compact?: boolean;
};

/** Visual 0-100 Eco-Score bar with an optional marker for a baseline score. */
export function ScoreMeter({ score, compareTo = null, compact = false }: Props) {
  if (score === null) return null;
  const pct = Math.max(0, Math.min(100, score));
  const basePct = compareTo !== null ? Math.max(0, Math.min(100, compareTo)) : null;

  return (
    <div className={`score-meter ${compact ? "compact" : ""}`} aria-hidden="true">
      <div className="meter-track">
        {basePct !== null && (
          <span className="meter-baseline" style={{ left: `${basePct}%` }} title={`Original: ${compareTo}`} />
        )}
        <span className="meter-marker" style={{ left: `${pct}%` }} />
      </div>
      {!compact && (
        <div className="meter-scale">
          <span>F · High impact</span>
          <span>A · Low impact</span>
        </div>
      )}
    </div>
  );
}
