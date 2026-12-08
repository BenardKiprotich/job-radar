import { SENIORITY_LABEL, type HuntJob } from "@/lib/hunt";
import { SkillFit } from "@/components/skill-fit";

/** Why a job scores what it does: reasons, level, CV match and the skills split. */
export function FitSummary({ fit: f }: { fit: HuntJob }) {
  return (
    <div className="grid gap-4 text-sm">
      {f.reasons.length > 0 && (
        <ul className="grid gap-1 text-muted-foreground">
          {f.reasons.map((r) => (
            <li key={r}>· {r}</li>
          ))}
        </ul>
      )}
      {(f.experience_years || f.seniority !== "not stated") && (
        <p className="text-xs text-muted-foreground">
          Level:{" "}
          {f.experience_years
            ? `${f.experience_years}+ years of experience asked`
            : SENIORITY_LABEL[f.seniority]}
        </p>
      )}
      {f.cv_match?.score != null && (
        <div className="text-xs">
          <p>
            <span className="font-medium">CV match {f.cv_match.score}%</span>
            <span className="text-muted-foreground">
              {" "}
              — {f.cv_match.matched.length} of{" "}
              {f.cv_match.matched.length + f.cv_match.missing.length} skills
            </span>
          </p>
          {f.cv_match.missing.length > 0 && (
            <p className="mt-0.5 text-muted-foreground">
              Missing from your CV: {f.cv_match.missing.join(", ")}
            </p>
          )}
        </div>
      )}
      <SkillFit skills={f.skills} />
      {f.filtered_reason && (
        <p className="text-xs text-warning">Outside your criteria: {f.filtered_reason}</p>
      )}
    </div>
  );
}
