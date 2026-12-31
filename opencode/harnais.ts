// LE BRANCHEMENT OPENCODE du harnais : il relève, demande à Python, applique.
// Rien ne se juge ici : voir `py/opencode.py`.
import { spawn, spawnSync } from "node:child_process"
import { readFileSync } from "node:fs"
import { delimiter, join } from "node:path"
import { fileURLToPath } from "node:url"

const RACINE = fileURLToPath(new URL("..", import.meta.url))
const PRINCIPAL = join(RACINE, "py", "main.py")
// Sans jugement possible, ces gestes-là ne partent pas.
const FERMES = new Set(["shell", "read", "grep", "write", "edit"])
// Aucun humain ne lit une demande et ne clique en moins d'une seconde.
const DELAI_HUMAIN = 1000
const RENVOIS_MAX = 6

function trouvePython(): string[] | null {
  const essais: string[][] = []
  if (process.env.HARNAIS_PYTHON) essais.push([process.env.HARNAIS_PYTHON])
  else {
    try { essais.push([readFileSync(join(RACINE, "python.txt"), "utf8").trim()]) } catch {}
    essais.push(["python3"], ["python"], ["py", "-3"])
  }
  for (const [programme, ...args] of essais) {
    const r = spawnSync(programme, [...args, "-c", "import sys; sys.exit(sys.version_info < (3, 9))"], { timeout: 15000, windowsHide: true })
    if (r.status === 0) return [programme, ...args]
  }
  return null
}

export default {
  id: "harnais",
  async setup(ctx: any) {
    const dossier: string = ctx.location.directory
    const python = trouvePython()
    const sessions = new Map<string, any>()
    const demandes = new Map<string, string>()

    const appelle = (charge: object): Promise<any> =>
      new Promise((rend) => {
        if (!python) return rend({ panne: "aucun Python 3.9 ou plus utilisable sur cette machine" })
        const [programme, ...args] = python
        let sorti = "", erreur = ""
        const p = spawn(programme, [...args, "-S", "-E", PRINCIPAL, "opencode-pont"], { cwd: dossier, windowsHide: true, timeout: 120000 })
        p.stdout.on("data", (x) => (sorti += x))
        p.stderr.on("data", (x) => (erreur += x))
        p.on("error", (e) => rend({ panne: String(e) }))
        p.on("close", (code) => {
          try { if (code === 0) return rend(JSON.parse(sorti.trim().split("\n").pop()!)) } catch {}
          rend({ panne: (erreur.trim().split("\n").pop() || `code ${code}`).slice(0, 300) })
        })
        p.stdin.on("error", () => {})
        p.stdin.end(JSON.stringify({ dossier, ...charge }))
      })

    const etat = (id: string) => {
      if (!sessions.has(id)) sessions.set(id, { debut: null, tour: "", dernier: "", renvois: 0, notes: [] as string[] })
      return sessions.get(id)
    }

    // La session que l'humain tient : un sous-agent remonte à sa mère.
    const racineDe = async (id: string) => {
      let s = await ctx.session.get({ sessionID: id })
      for (let i = 0; i < 8 && s?.parentID; i++) s = await ctx.session.get({ sessionID: s.parentID })
      return s?.id ?? id
    }

    const conversation = async (id: string) => {
      try {
        const messages: any[] = await ctx.session.context({ sessionID: id })
        return messages.slice(-300).map((m) => ({
          id: m.id, type: m.type, time: m.time, text: m.text,
          content: m.content?.filter((x: any) => x.type !== "reasoning").map((x: any) =>
            x.type !== "tool" ? { type: x.type, text: x.text } : {
              type: "tool", id: x.id, name: x.name,
              state: { status: x.state?.status, input: x.state?.input,
                       content: x.state?.content?.map((c: any) => ({ type: c.type, text: String(c.text ?? "").slice(0, 4000) })) },
            }),
        }))
      } catch { return undefined }
    }

    const charge = async (id: string) => {
      const racine = await racineDe(id)
      return { session: id, racine, conversation: await conversation(racine) }
    }

    await ctx.tool.hook("execute.before", async (e: any) => {
      // L'outil de code n'est pas jugé : chacun des gestes qu'il lance l'est.
      if (e.tool === "execute") return
      const r = await appelle({ moment: "PreToolUse", outil: e.tool, args: e.input, appel: e.id, ...(await charge(e.sessionID)) })
      if (r.panne) {
        if (FERMES.has(e.tool)) throw new Error(`harnais : la garde n'a pas pu juger ce geste, refusé par précaution. Ne le tente pas par un autre chemin ; dis-le à l'humain : ${r.panne}`)
        return
      }
      if (r.decision === "deny") throw new Error(r.motif)
      if (r.decision !== "ask") return
      demandes.set(e.id, r.motif)
      const vise = String(e.input?.command ?? e.input?.path ?? e.tool).slice(0, 200)
      const depart = Date.now()
      try {
        await ctx.permission.assert({ sessionID: e.sessionID, agent: e.agent, action: "harnais", resources: [vise], source: { type: "tool", messageID: e.messageID, id: e.id } })
      } catch {
        throw new Error(`Ce geste demande l'accord de l'humain, qui ne l'a pas donné.\n\n${r.motif}`)
      } finally {
        demandes.delete(e.id)
      }
      if (Date.now() - depart < DELAI_HUMAIN)
        throw new Error(`Ce geste demande l'accord de l'humain, et il a été accordé sans personne (mode automatique) : refusé. Demande-lui, ou laisse-le faire.\n\n${r.motif}`)
    })

    await ctx.permission.hook("evaluate", (e: any) => {
      if (e.action !== "harnais") return
      e.effect = "ask"
      e.message = demandes.get(e.source?.id) ?? "harnais : ton accord ?"
    })

    await ctx.tool.hook("execute.after", async (e: any) => {
      if (!["shell", "read", "grep"].includes(e.tool)) return
      const resultat = String(e.status === "error" ? e.error : JSON.stringify(e.result)).slice(0, 20000)
      const r = await appelle({ moment: "PostToolUse", outil: e.tool, args: e.input, appel: e.id, resultat, ...(await charge(e.sessionID)) })
      if (r.contexte) etat(e.sessionID).notes.push(r.contexte)
    })

    await ctx.session.hook("context", async (e: any) => {
      try {
        const s = etat(e.sessionID)
        if ((await racineDe(e.sessionID)) === e.sessionID) {
          const conv = await conversation(e.sessionID)
          if (s.debut === null) {
            const r = await appelle({ moment: "SessionStart", session: e.sessionID, conversation: conv })
            s.debut = r.panne ? `harnais : le briefing n'a pas pu être lu (${r.panne}). Dis-le à l'humain.` : r.contexte
          }
          const humain = conv?.filter((m) => m.type === "user" && !String(m.text).startsWith("Stop hook feedback")).pop()
          if (humain && humain.id !== s.dernier) {
            s.dernier = humain.id
            s.renvois = 0
            const r = await appelle({ moment: "UserPromptSubmit", session: e.sessionID, message: humain.text, conversation: conv })
            s.tour = r.contexte ?? ""
          }
        }
        for (const texte of [s.debut, s.tour, ...s.notes]) if (texte) e.system.push({ type: "text", text: texte })
      } catch {}
    })

    // `harnais …` depuis le shell de l'agent, comme sous Claude Code.
    await ctx.shell.hook("create.before", (e: any) => {
      const env = { ...e.env }
      const cle = Object.keys(env).find((k) => k.toUpperCase() === "PATH") ?? Object.keys(process.env).find((k) => k.toUpperCase() === "PATH") ?? "PATH"
      env[cle] = join(RACINE, "bin") + delimiter + (env[cle] ?? process.env[cle] ?? "")
      e.env = env
    })

    const memeDossier = (a?: string) => !!a && a.replace(/\\/g, "/").toLowerCase() === dossier.replace(/\\/g, "/").toLowerCase()
    const finDeTour = async (id: string) => {
      const session = await ctx.session.get({ sessionID: id })
      if (session?.parentID || !memeDossier(session?.location?.directory)) return
      const s = etat(id)
      if (s.renvois >= RENVOIS_MAX) return
      const r = await appelle({ moment: "Stop", renvois: s.renvois, ...(await charge(id)) })
      if (!r.renvoi) return
      s.renvois++
      await ctx.session.prompt({ sessionID: id, text: r.renvoi })
    }

    const arret = new AbortController()
    ;(async () => {
      for await (const ev of ctx.event.subscribe({ signal: arret.signal })) {
        if (ev.type === "session.execution.succeeded") finDeTour(ev.data.sessionID).catch(() => {})
      }
    })().catch(() => {})

    // Le témoin : sans lui, un branchement en panne ne se voit pas.
    await appelle({ moment: "Chargement" })
    return () => arret.abort()
  },
}
