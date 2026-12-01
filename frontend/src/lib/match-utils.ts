import type { FactorBreakdown, MatchLevel } from "@/types/api";

export function formatMatchScore(score: number | null | undefined): string {
  if (score == null || Number.isNaN(score)) {
    return "Not enough information";
  }
  return `${Math.round(score)}%`;
}

export function formatWeight(weight: number | null | undefined): string {
  if (weight == null || Number.isNaN(weight)) return "—";
  return `${Math.round(weight * 100)}%`;
}

export function factorLabel(factor: string): string {
  const labels: Record<string, string> = {
    skills: "Skills",
    title: "Job title",
    experience: "Experience",
    location: "Location",
  };
  return labels[factor] ?? factor;
}

export function findFactor(
  breakdown: FactorBreakdown[] | undefined,
  name: string,
): FactorBreakdown | undefined {
  return breakdown?.find((item) => item.factor === name);
}

export function matchLevelTone(
  level: MatchLevel | string | null | undefined,
): "excellent" | "good" | "moderate" | "low" | "unknown" {
  switch ((level ?? "").toLowerCase()) {
    case "excellent":
      return "excellent";
    case "good":
      return "good";
    case "moderate":
      return "moderate";
    case "low":
      return "low";
    default:
      return "unknown";
  }
}
