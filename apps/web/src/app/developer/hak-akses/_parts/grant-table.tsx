"use client";

import { useTranslations } from "next-intl";
import { Fragment, useState } from "react";

import { VIEWS } from "@/components/views";
import { type ActionChange, edge, type GrantChange, type Matrix } from "@/lib/api";
import type { Level } from "@/lib/features";
import { useSubmit } from "@/lib/use-submit";

type Role = Matrix["roles"][number];
type Feature = Matrix["features"][number];

// a feature's name is its sidebar entry's (shell.nav.<view id>)
const VIEW_OF: Record<string, string> = Object.fromEntries(VIEWS.map((v) => [v.feature, v.id]));

const keyOf = (role: string, feature: string): string => `${role}/${feature}`;

/** The table's unsaved changes, kept only where they differ from what the server holds. */
function useDraft(matrix: Matrix) {
  const [draft, setDraft] = useState<Record<string, GrantChange>>({});
  const [ticks, setTicks] = useState<Record<string, ActionChange>>({});
  const saved = (role: string, feature: string): Level | null =>
    matrix.grants[role]?.[feature] ?? null;
  const held = (role: string, feature: string, action: string): boolean =>
    matrix.actions[role]?.[feature]?.includes(action) ?? false;
  const levelOf = (role: string, feature: string): Level | null => {
    const change = draft[keyOf(role, feature)];
    return change === undefined ? saved(role, feature) : change.level;
  };
  return {
    changes: Object.values(draft),
    actions: Object.values(ticks),
    levelOf,
    // an action counts only while the role can open the feature: no level, no action (the server drops them too)
    hasAction: (role: string, feature: string, action: string): boolean => {
      if (levelOf(role, feature) === null) return false;
      const tick = ticks[`${keyOf(role, feature)}/${action}`];
      return tick === undefined ? held(role, feature, action) : tick.on;
    },
    pick: (role: string, feature: string, level: Level | null) => {
      setDraft((d) => {
        const key = keyOf(role, feature);
        const rest = Object.entries(d).filter(([k]) => k !== key);
        if (saved(role, feature) !== level) rest.push([key, { role, feature, level }]);
        return Object.fromEntries(rest);
      });
      if (level === null)
        setTicks((d) =>
          Object.fromEntries(
            Object.entries(d).filter(([k]) => !k.startsWith(`${keyOf(role, feature)}/`)),
          ),
        );
    },
    tick: (role: string, feature: string, action: string, on: boolean) =>
      setTicks((d) => {
        const key = `${keyOf(role, feature)}/${action}`;
        const rest = Object.entries(d).filter(([k]) => k !== key);
        if (held(role, feature, action) !== on) rest.push([key, { role, feature, action, on }]);
        return Object.fromEntries(rest);
      }),
    clear: () => {
      setDraft({});
      setTicks({});
    },
  };
}

function LockIcon({ label }: { label: string }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" role="img" aria-label={label}>
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </svg>
  );
}

interface CellProps {
  label: string;
  level: Level | null;
  locked: boolean;
  onPick: (level: Level | null) => void;
}

/** One role's level on one feature: a choice, or a locked text (the Developer's own, a Developer-only feature). */
function GrantCell({ label, level, locked, onPick }: CellProps) {
  const t = useTranslations("grantsPage");
  if (locked)
    return (
      <span className="muted">
        {t(level ?? "none")} <LockIcon label={t("locked")} />
      </span>
    );
  return (
    <select
      name={label}
      autoComplete="off"
      aria-label={label}
      value={level ?? ""}
      onChange={(e) => onPick(e.target.value === "" ? null : (e.target.value as Level))}
    >
      <option value="">{t("none")}</option>
      <option value="VIEW">{t("VIEW")}</option>
      <option value="EDIT">{t("EDIT")}</option>
    </select>
  );
}

interface GrantTableProps {
  matrix: Matrix;
  onSaved: (fresh: Matrix) => void;
  onError: (e: unknown) => void;
}

type Draft = ReturnType<typeof useDraft>;

/** One feature's row: its name, then its level for each role. */
function GrantRow({ feature, roles, draft }: { feature: Feature; roles: Role[]; draft: Draft }) {
  const t = useTranslations("grantsPage");
  const nav = useTranslations("shell.nav");
  const view = VIEW_OF[feature.code];
  const name = view === undefined ? feature.code : nav(view);
  return (
    <tr>
      <td>
        <strong>{name}</strong>
      </td>
      {roles.map((r) => (
        <td key={r.code} data-label={r.name}>
          <GrantCell
            label={t("cell", { feature: name, role: r.name })}
            // a Developer-only feature is never another role's, whatever a stray row says (as the proxy counts it)
            level={feature.locked && !r.locked ? null : draft.levelOf(r.code, feature.code)}
            locked={r.locked || feature.locked}
            onPick={(level) => draft.pick(r.code, feature.code, level)}
          />
        </td>
      ))}
    </tr>
  );
}

/** One action under a feature (Dokumen: Buat manual, Ubah, Batalkan): a tick per role, open only while the role can open the feature. */
function ActionRow(props: { feature: Feature; action: string; roles: Role[]; draft: Draft }) {
  const { feature, action, roles, draft } = props;
  const t = useTranslations("grantsPage");
  const names = useTranslations("actions");
  const name = names(`${feature.code}.${action}`);
  return (
    <tr className="action-row">
      <td>{name}</td>
      {roles.map((r) => {
        const on = draft.hasAction(r.code, feature.code, action);
        return (
          <td key={r.code} data-label={r.name}>
            {r.locked ? (
              <span className="muted">
                {t(on ? "actionOn" : "none")} <LockIcon label={t("locked")} />
              </span>
            ) : (
              <input
                type="checkbox"
                name={`${r.code}-${feature.code}-${action}`}
                aria-label={t("cell", { feature: name, role: r.name })}
                checked={on}
                disabled={draft.levelOf(r.code, feature.code) === null}
                onChange={(e) => draft.tick(r.code, feature.code, action, e.target.checked)}
              />
            )}
          </td>
        );
      })}
    </tr>
  );
}

/** Feature by role: every cell a level, one Simpan for all the changes. */
export function GrantTable({ matrix, onSaved, onError }: GrantTableProps) {
  const t = useTranslations("grantsPage");
  const draft = useDraft(matrix);
  const { saving, submit } = useSubmit(onError);
  const count = draft.changes.length + draft.actions.length;
  const save = () =>
    submit(async () => {
      const fresh = await edge.saveMatrix(draft.changes, draft.actions);
      draft.clear();
      onSaved(fresh);
    });
  return (
    <section className="panel table-panel">
      <div className="table-head">
        <h2>{t("listTitle")}</h2>
        <div className="table-tools">
          <button
            type="button"
            className="primary"
            disabled={count === 0 || saving}
            onClick={() => void save()}
          >
            {saving ? t("saving") : t("save", { count })}
          </button>
        </div>
      </div>
      <div className="table-wrap">
        <table className="table cards">
          <thead>
            <tr>
              <th>{t("feature")}</th>
              {matrix.roles.map((r) => (
                <th key={r.code}>{r.name}</th>
              ))}
            </tr>
          </thead>
          <GrantBody matrix={matrix} draft={draft} />
        </table>
      </div>
    </section>
  );
}

/** Each feature's row, then a row per action it has. */
function GrantBody({ matrix, draft }: { matrix: Matrix; draft: Draft }) {
  return (
    <tbody>
      {matrix.features.map((f) => (
        <Fragment key={f.code}>
          <GrantRow feature={f} roles={matrix.roles} draft={draft} />
          {f.actions.map((a) => (
            <ActionRow key={a} feature={f} action={a} roles={matrix.roles} draft={draft} />
          ))}
        </Fragment>
      ))}
    </tbody>
  );
}
