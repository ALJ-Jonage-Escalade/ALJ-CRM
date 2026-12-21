/* Changes made offline on the competitions screen, sent when the network comes back (plan D2). Port of the outbox of
   the former phone page (web/competitions.html): same entries in the same store (lib/store.ts "outbox"), so what that
   page queued is sent by the app.

   Without network a coach can still switch « Participe » on a competitor already listed: the change
   shows at once, is kept on the device and is sent later with the participant's `updated_at` the coach saw
   (unchanged_since). The server refuses it when the participant changed meanwhile (another coach, the office, a
   payment) or the competition was archived: the change is then dropped and the coach told, never merged.
   - queue(): a second change of the same competitor replaces the first; switching back to the value the server has cancels it.
   - replay(): oldest first. A refused change is dropped and listed; without network, with the server down or busy,
     what is left stays for the next try; a 401/403 stops everything (role lost: the caller wipes the store). */
import { shallowRef, type Ref } from "vue";
import { ApiError } from "../../lib/client";
import type { OfflineStore } from "../../lib/store";
import type { Competition, Participant } from "./competitions";
import { plural } from "../../lib/text";

/** « Participe », the only flag queued; named in the entries, whose stored format is kept. */
const FLAG = "selectionne";
const QUEUED_URL = /^\/api\/competitions\/(\d+)\/participants\/(\d+)$/;

/** An entry of the store's outbox, as the former page wrote it. */
export interface QueuedChange {
  key: string;
  uid: string;
  flag: typeof FLAG;
  value: boolean;
  url: string;
  unchanged_since: string;
  /** « NOM Prénom (Compétition) », for the refusal message */
  label: string;
  queuedAt: number;
}

/** Sends one change; resolves with the competition as written, rejects with an ApiError. */
export type SendChange = (
  competitionId: number,
  adherentId: number,
  body: { selectionne: boolean; unchanged_since: string },
) => Promise<Competition>;

export interface ReplayResult {
  /** Changes taken out of the outbox (sent or refused). */
  done: number;
  /** « label : reason » of each refused change. */
  refused: string[];
  /** 401/403: the account lost its role, nothing more was sent. */
  denied: boolean;
}

export interface Outbox {
  /** The changes waiting, by key. */
  changes: Readonly<Ref<ReadonlyMap<string, QueuedChange>>>;
  /** Reads the changes this user left in the store (null: signed out, nothing). */
  load(uid: string | null): Promise<void>;
  queue(uid: string, competition: Competition, participant: Participant, value: boolean): Promise<void>;
  /** Drops the change waiting for this competitor, if any (a newer one is being sent online). */
  cancel(competitionId: number, adherentId: number): Promise<void>;
  pending(competitionId: number, adherentId: number | null | undefined): QueuedChange | undefined;
  /** null: nothing to send, or already sending. */
  replay(uid: string): Promise<ReplayResult | null>;
  /** Forgets the changes in memory (the store is wiped by clearAll: logout, role lost). */
  forget(): void;
}

export const outboxKey = (competitionId: number, adherentId: number): string => `${competitionId}:${adherentId}:${FLAG}`;

export function refusalText(error: ApiError): string {
  if (error.code === "changed") {
    return "modifié entre-temps sur un autre appareil";
  }
  if (error.code === "already_paid") {
    return "a payé entre-temps : passez par l'annulation";
  }
  if (error.code === "competition_closed") {
    return "compétition archivée";
  }
  if (error.status === 404) {
    return "n'est plus inscrit à cette compétition";
  }
  return error.message || `HTTP ${error.status}`;
}

/** Network down, server down or busy: kept for the next try. */
const retryLater = (e: ApiError) => e.status === 0 || e.status >= 500 || e.status === 429;

function isValid(entry: QueuedChange, uid: string): boolean {
  // Only the route and flag the queue allows, for this account (the store is local data)
  return entry.uid === uid && QUEUED_URL.test(String(entry.url)) && entry.flag === FLAG && typeof entry.value === "boolean";
}

/** Why a change was not sent: kept for the next try, the account lost its role (stop), or refused (dropped). */
type SendFailure = { kind: "retry" } | { kind: "denied" } | { kind: "refused"; reason: string };

const INVALID: SendFailure = { kind: "refused", reason: "modification non valide, non envoyée" };

function sendFailure(error: unknown): SendFailure {
  if (!(error instanceof ApiError)) {
    // A bug, not an outage: the change is dropped and named, rather than retried forever
    console.error("Envoi différé :", error);
    return { kind: "refused", reason: "erreur inattendue" };
  }
  if (retryLater(error)) {
    return { kind: "retry" };
  }
  if (error.status === 401 || error.status === 403) {
    return { kind: "denied" };
  }
  return { kind: "refused", reason: refusalText(error) };
}

/** Sends a valid change. */
async function sendEntry(send: SendChange, entry: QueuedChange): Promise<SendFailure | null> {
  const [, competitionId, adherentId] = QUEUED_URL.exec(entry.url)!.map(Number);
  try {
    await send(competitionId!, adherentId!, { selectionne: entry.value, unchanged_since: String(entry.unchanged_since ?? "") });
    return null;
  } catch (error) {
    return sendFailure(error);
  }
}

export function pendingLine(count: number): string {
  return count ? ` · ⏳ ${count} modification${plural(count)} à envoyer` : "";
}

/** The toast after a replay. */
export function replayMessage(result: ReplayResult): string {
  const n = result.refused.length;
  if (!n) {
    return "☁️ Modifications faites hors ligne envoyées.";
  }
  return `⚠️ ${n} modification${plural(n)} faite${plural(n)} hors ligne refusée${plural(n)} : ${result.refused.join(" ; ")}`;
}

export function createOutbox(store: OfflineStore, send: SendChange, now: () => number = Date.now): Outbox {
  const changes = shallowRef<ReadonlyMap<string, QueuedChange>>(new Map());
  let replaying = false;
  let generation = 0; // forget() or another load: a replay or load still running is dropped

  function set(update: (m: Map<string, QueuedChange>) => void): void {
    const next = new Map(changes.value);
    update(next);
    changes.value = next;
  }

  async function load(uid: string | null): Promise<void> {
    const mine = ++generation;
    changes.value = new Map();
    if (!uid) {
      return;
    }
    const entries = await store.queued(uid);
    // Entries are checked when sent: one written by another version is refused then, not lost silently
    if (mine === generation) {
      changes.value = new Map(entries.map((e) => [e.key, e as unknown as QueuedChange]));
    }
  }

  async function queue(uid: string, competition: Competition, participant: Participant, value: boolean): Promise<void> {
    const adherentId = Number(participant.adherent_id);
    const key = outboxKey(competition.id, adherentId);
    if (value === !!participant.selectionne) {
      return cancel(competition.id, adherentId);
    }
    const change: QueuedChange = {
      key,
      uid,
      flag: FLAG,
      value,
      url: `/api/competitions/${competition.id}/participants/${adherentId}`,
      unchanged_since: String(participant.updated_at ?? ""),
      label: `${participant.nom ?? ""} ${participant.prenom ?? ""} (${competition.nom || "compétition"})`.trim(),
      queuedAt: changes.value.get(key)?.queuedAt ?? now(),
    };
    set((m) => m.set(key, change));
    await store.queue(uid, { ...change });
  }

  async function cancel(competitionId: number, adherentId: number): Promise<void> {
    const key = outboxKey(competitionId, adherentId);
    set((m) => m.delete(key));
    await store.unqueue(key);
  }

  function pending(competitionId: number, adherentId: number | null | undefined): QueuedChange | undefined {
    return adherentId == null ? undefined : changes.value.get(outboxKey(competitionId, adherentId));
  }

  /* Out of the outbox, unless changed again meanwhile: the newer change stays. */
  async function drop(entry: QueuedChange): Promise<void> {
    if (changes.value.get(entry.key) !== entry) {
      return;
    }
    set((m) => m.delete(entry.key));
    await store.unqueue(entry.key);
  }

  async function replay(uid: string): Promise<ReplayResult | null> {
    if (replaying || !changes.value.size) {
      return null;
    }
    replaying = true;
    const mine = generation;
    const result: ReplayResult = { done: 0, refused: [], denied: false };
    try {
      for (const entry of [...changes.value.values()].sort((a, b) => a.queuedAt - b.queuedAt)) {
        if (mine !== generation) {
          return null;
        }
        const failure = isValid(entry, uid) ? await sendEntry(send, entry) : INVALID;
        if (failure?.kind === "retry") {
          break;
        }
        if (failure?.kind === "denied") {
          result.denied = true;
          return result;
        }
        if (failure) {
          result.refused.push(`${entry.label || "?"} : ${failure.reason}`);
        }
        if (mine !== generation) {
          return null;
        }
        await drop(entry);
        result.done++;
      }
    } finally {
      replaying = false;
    }
    return result.done ? result : null;
  }

  function forget(): void {
    generation++;
    changes.value = new Map();
  }

  return { changes, load, queue, cancel, pending, replay, forget };
}
