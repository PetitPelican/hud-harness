#!/bin/bash
# LA CONVERSION EN ÉQUIPE RELUE CONTRE SON TÉMOIN FIGÉ.
#
#     bash controles/equipe.sh [binaire]             compare au témoin
#     bash controles/equipe.sh --figer [binaire]     refait le témoin : relire son `git diff`
#
# Tout se joue sous une MAISON FABRIQUÉE (HOME) : la conversion regarde la
# mémoire automatique rangée sous `~/.claude/projects/` et ancre ses refus sur
# `~/`.
#
# Cas, chacun avec ce qu'il sépare :
#   brain-mono   brain/ + réglages avec hooks + .mcp.json + mémoire auto
#                → esprit descendu d'un cran, réglages repris, hooks retirés,
#                  deny ancrés sur ~/, mémoire auto laissée où elle est
#   brain-multi  le même, UN agent de plus               → n'emporte rien, ajoute
#   sans-faits   pas de brain/fact                       → REFUS, rien d'écrit
#   collision    « Q A » et « Q-A »                      → REFUS, même mémoire auto
# Pour chacun : la sortie, l'arbre après, et le contenu des fichiers posés.
# Puis ce que des octets ne disent pas : un agent né de la conversion reçoit-il
# son briefing ? Tout peut être juste et le dispositif rester muet.
set -u
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(dirname "$ICI")"
T="$ICI/temoins/equipe"
MODE=compare; if [ "${1:-}" = "--figer" ]; then MODE=figer; shift; fi
B="${1:-${HARNAIS_BIN:-$DEPOT/bin/harnais}}"; CMD=("$B" equipe)
# Le chemin RÉSOLU : les deux programmes résolvent la racine du projet, et
# /var/folders est un lien vers /private/var/folders — sans ça la maison ne se
# neutraliserait pas dans leurs sorties.
M="$(cd "$(mktemp -d)" && pwd -P)/maison"; mkdir -p "$M/.claude/projects"; S="$(mktemp -d)"
JOUR=$(date +%Y-%m-%d); JOURC=$(date +%Y%m%d)
slug() { printf '%s' "$1" | sed 's/[^A-Za-z0-9]\{1,\}/-/g'; }
# La maison se retrouve aussi SLUGIFIÉE dans les adresses de mémoire auto.
neutre() { sed -e "s|$M|<MAISON>|g" -e "s|$(slug "$M")|<MAISON-SLUG>|g" \
  -e "s|$JOUR|<JOUR>|g" -e "s|$JOURC|<JOURC>|g" -e "s|$(date +%Y-%m)|<MOIS>|g"; }
depot() { git -C "$1" init -q -b main; git -C "$1" config user.email e@x; git -C "$1" config user.name e; }
commit() { git -C "$1" add -A >/dev/null; git -C "$1" commit -qm c >/dev/null; }
reglages='{"permissions":{"allow":["Bash(ls:*)"],"deny":["Edit(~/x/agents/vieux/**)"]},"hooks":{"Stop":[{"hooks":[{"type":"command","command":"a"},{"type":"command","command":"b"}]}]}}'

# ── brain-mono ─────────────────────────────────────────────────────────
P="$M/Agentic/brain-mono"; mkdir -p "$P/brain/fact" "$P/brain/mind" "$P/.claude"; depot "$P"
printf -- '---\ncap: essai\n---\n' > "$P/brain/fact/base.md"
printf -- '---\nmaj: 2026-01-01\n---\n# état\n' > "$P/brain/mind/state.md"; printf '# à faire\n' > "$P/brain/mind/todo.md"
printf '%s\n' "$reglages" > "$P/.claude/settings.json"; printf '{"mcpServers":{}}\n' > "$P/.mcp.json"
commit "$P"
A="$M/.claude/projects/$(slug "$P")"; mkdir -p "$A/memory"; printf '{}\n' > "$A/f1.jsonl"; printf 'n\n' > "$A/memory/n.md"

# ── sans-faits, collision ──────────────────────────────────────────────
R="$M/Agentic/sans-faits"; mkdir -p "$R/src"; depot "$R"; printf 'x\n' > "$R/src/a"; commit "$R"
C="$M/Agentic/collision"; mkdir -p "$C/brain/fact" "$C/brain/mind"; depot "$C"
printf -- '---\ncap: c\n---\n' > "$C/brain/fact/base.md"; printf '# é\n' > "$C/brain/mind/state.md"; commit "$C"

joue() {  # nom projet agents [--apply]
  local nom="$1" p="$2" ag="$3"; shift 3
  ( cd /tmp && HOME="$M" "${CMD[@]}" --project-root "$p" --agents "$ag" "$@" ) > "$S/$nom.sortie" 2>&1
  echo "rc=$?" >> "$S/$nom.sortie"
}
etat() {  # nom projet — l'arbre, puis chaque fichier posé
  local nom="$1" p="$2"
  { (cd "$p" && find . -path ./.git -prune -o -print | LC_ALL=C sort)
    echo "── mémoire auto"; (cd "$M/.claude/projects" && find . | LC_ALL=C sort)
    for f in $(cd "$p" && find . -path ./.git -prune -o -type f \( -name '*.md' -o -name '*.json' \) -print | LC_ALL=C sort); do
      echo "── $f"; cat "$p/$f"; done
  } > "$S/$nom.etat" 2>&1
}
joue brain-mono-blanc "$P" PO,QA;          etat brain-mono-blanc "$P"
joue brain-mono "$P" PO,QA --apply;        etat brain-mono "$P"
joue brain-multi "$P" OPS --apply;         etat brain-multi "$P"
joue sans-faits "$R" A,B --apply;          etat sans-faits "$R"
joue collision "$C" "Q A,Q-A" --apply;     etat collision "$C"

ecarts=0
ko() { echo "  ✗ $1"; ecarts=$((ecarts+1)); }

# ── LE SENS, AVANT LES OCTETS : ce qui empêche de figer une conversion fausse.
[ "$(sed -n '/^── mémoire auto/q;p' "$S/brain-mono-blanc.etat" | grep -c agents)" = 0 ] || ko "le blanc a écrit"
[ -d "$P/brain/workspace/.etat" ] || ko "le carnet d'équipe n'est pas amorcé : ses entrées resteront muettes"
for n in PO QA OPS; do
  [ -f "$P/brain/mind/$n/state.md" ] || ko "$n : pas d'état"
done
o=$(cd "$P/agents/QA" && printf '{"session_id":"conv","cwd":"%s","hook_event_name":"SessionStart"}' "$P/agents/QA" \
  | HOME="$M" CLAUDE_PROJECT_DIR="$P/agents/QA" "$B" briefing 2>&1)
if grep -q additionalContext <<<"$o"; then echo "  ✓ un agent né de la conversion reçoit son briefing"
else ko "un agent né de la conversion ne reçoit AUCUN briefing"; fi

if [ "$MODE" = figer ]; then
  [ "$ecarts" = 0 ] || { echo "REFUS de figer : $ecarts écart(s)"; exit 1; }
  rm -rf "$T"; mkdir -p "$T"
  for f in "$S"/*; do neutre < "$f" > "$T/$(basename "$f")"; done
  echo "figé : $(ls "$T" | wc -l | tr -d ' ') fichiers dans $T"; exit 0
fi
for f in "$S"/*; do
  n=$(basename "$f")
  if neutre < "$f" | cmp -s - "$T/$n"; then echo "  ✓ $n"
  else ko "$n"; neutre < "$f" | diff "$T/$n" - | head -14; fi
done
# le contre-exemple : un témoin d'une autre conversion ne doit pas passer
if neutre < "$S/brain-multi.sortie" | cmp -s - "$T/brain-mono.sortie"; then
  ko "contre-exemple : deux conversions différentes rendent pareil"
else echo "  ✓ contre-exemple : deux conversions différentes se distinguent"; fi
echo "$ecarts écart(s)"
[ "$ecarts" = 0 ]
