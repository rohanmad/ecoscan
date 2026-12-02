/** Plain-language helpers for the numbers EcoSwap shows people. */

export function scoreLabel(score: number | null): string {
  if (score === null) return "No Eco-Score";
  if (score >= 75) return "Very low impact";
  if (score >= 50) return "Lower impact";
  if (score >= 25) return "Moderate impact";
  return "High impact";
}

export function nutriLabel(grade: string | null): string | null {
  return grade ? `Nutri-Score ${grade.toUpperCase()}` : null;
}

export function novaLabel(group: number | null): string | null {
  const labels: Record<number, string> = {
    1: "NOVA 1: unprocessed or minimally processed",
    2: "NOVA 2: processed culinary ingredient",
    3: "NOVA 3: processed food",
    4: "NOVA 4: ultra-processed",
  };
  return group === null ? null : (labels[group] ?? null);
}

export function similarityLabel(similarity: number): string {
  const percent = Math.round(similarity * 100);
  return `${percent}% of its categories match`;
}

export function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return `${count} ${count === 1 ? singular : plural}`;
}
