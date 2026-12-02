import { scoreLabel } from "../format";

type Props = {
  score: number | null;
  grade: string | null;
  size?: "small" | "large";
};

export function EcoBadge({ score, grade, size = "small" }: Props) {
  const known = score !== null;
  const tone = !known ? "unknown" : score >= 50 ? "good" : score >= 25 ? "mid" : "poor";
  return (
    <span className={`eco-badge ${tone} ${size}`} title={known ? scoreLabel(score) : "No Eco-Score"}>
      <span className="eco-grade">{grade ? grade.toUpperCase() : "–"}</span>
      <span className="eco-score">{known ? `${score}/100` : "No score"}</span>
    </span>
  );
}
