<script setup lang="ts">
/* Adhérents › Juges: the club's competition judges (plans/judges.md). Coaches read; admins add and remove them, and
   the FFME import adds the members with a first judge diploma. A member's details and diplomas are those of their
   record (FFME import), which their panel opens; a parent's are typed here. A member's judge diplomas can be typed too, until the
   next import replaces them. */
import { computed, inject, onMounted, ref } from "vue";
import DataTable from "../../components/DataTable.vue";
import type { DataColumn } from "../../components/dataTable";
import UiButton from "../../components/ui/UiButton.vue";
import UiCard from "../../components/ui/UiCard.vue";
import UiDialog from "../../components/ui/UiDialog.vue";
import UiToast from "../../components/ui/UiToast.vue";
import { AUTH_KEY } from "../../composables/auth";
import { dialogs } from "../../composables/dialogs";
import { useToast } from "../../composables/toast";
import { CLIENT_KEY, errorText, type Schemas } from "../../lib/client";
import { formatDayText } from "../../lib/format";
import { isAdmin } from "../../lib/roles";
import { plural } from "../../lib/text";
import { createJudgesApi } from "../../services/judges";
import JudgeAddDialog from "./JudgeAddDialog.vue";
import JudgeChildDialog from "./JudgeChildDialog.vue";
import JudgePanel from "./JudgePanel.vue";
import JudgesToCheck from "./JudgesToCheck.vue";
import {
  DISCIPLINE_LABEL,
  LEVEL_LABEL,
  expiryLabel,
  noQualification,
  parentJudges,
  personName,
  possibleChildrenLabel,
  qualificationLabel,
  shownJudges,
  typeLabel,
  type Candidate,
  type Judge,
  type JudgeChild,
  type JudgeFilters,
  type SuggestedChild,
} from "./judges";
import MemberDiplomasForm from "./MemberDiplomasForm.vue";
import { parentDraftOf, type ParentDraft, type ParentFields } from "./parentJudge";
import ParentJudgeForm from "./ParentJudgeForm.vue";
import ParentJudgeStatistics from "./ParentJudgeStatistics.vue";

const judgesApi = createJudgesApi(inject(CLIENT_KEY)!);
const auth = inject(AUTH_KEY)!;
const toast = useToast();

const admin = computed(() => auth.state.value.status === "signedIn" && isAdmin(auth.state.value.role));
const list = ref<Schemas["JudgeList"] | null>(null);
const judges = computed(() => list.value?.judges ?? []);
const filters = ref<JudgeFilters>({ search: "", discipline: "", level: "", validity: "" });
const shown = computed(() => shownJudges(judges.value, filters.value));
const shownParents = computed(() => parentJudges(judges.value, filters.value.search));
// Possible children of each judge, by judge id (admin)
const possibleChildren = ref<ReadonlyMap<number, SuggestedChild[]>>(new Map());
const toCheck = computed(() =>
  judges.value.flatMap((judge) => {
    const children = possibleChildren.value.get(judge.id);
    return children ? [{ judge, children }] : [];
  }),
);
const adding = ref(false);
const addingChild = ref(false);
const saving = ref(false);
// The judge whose panel is open: their id, so the panel follows the reloaded list
const selectedId = ref<number | null>(null);
const selected = computed(() => judges.value.find((j) => j.id === selectedId.value) ?? null);
// Edits the judge whose panel is open: a member's diplomas, or a parent's details (parentDraft)
const editing = ref(false);
const parentDraft = ref<ParentDraft | null>(null);
function edit(judge: Judge): void {
  parentDraft.value = judge.type === "PARENT" ? parentDraftOf(judge) : null;
  editing.value = true;
}

const COLUMNS: DataColumn<Judge>[] = [
  { id: "name", label: "Nom", value: personName },
  { id: "type", label: "Type", value: typeLabel },
  { id: "qualifications", label: "Qualifications", value: (j) => j.qualifications.map(qualificationLabel).join(", ") },
  {
    id: "season-competitions",
    label: "Compét. saison",
    title: "Compétitions de la saison en cours, à venir comprises",
    value: (j) => j.season_competition_count,
    descFirst: true,
  },
  {
    id: "last-competition",
    label: "Dernière compét.",
    title: "Date de la compétition la plus récente, à venir comprise",
    value: (j) => j.last_competition_date,
    descFirst: true,
    class: "whitespace-nowrap",
  },
];

const failed = (message: string): void => toast.show(`❌ ${message}`, 8000);

async function loadJudges(): Promise<void> {
  try {
    list.value = await judgesApi.list();
  } catch (e) {
    failed(`Juges illisibles : ${errorText(e)}`);
  }
}
async function loadPossibleChildren(): Promise<void> {
  try {
    const suggestions = await judgesApi.childSuggestions();
    possibleChildren.value = new Map(suggestions.judges.map(({ judge_id, children }) => [judge_id, children]));
  } catch (e) {
    failed(`Enfants possibles illisibles : ${errorText(e)}`);
  }
}
/** Apart from each other: the tables show without the suggestions. */
async function reload(): Promise<void> {
  await Promise.all([loadJudges(), admin.value && loadPossibleChildren()]);
}

/** Sends an added or edited judge, then closes the dialog; kept open when refused. saving: one at a time (a second
    click would add a parent twice). */
async function save(send: () => Promise<unknown>, done: string): Promise<void> {
  saving.value = true;
  try {
    await send();
    adding.value = false;
    editing.value = false;
    addingChild.value = false;
    toast.show(`✅ ${done}`);
    await reload();
  } catch (e) {
    failed(errorText(e));
  } finally {
    saving.value = false;
  }
}
const addMember = (member: Candidate): Promise<void> =>
  save(() => judgesApi.addMember(member.user_id), `Juge ajouté à la liste : ${member.name}.`);
const addParent = (childId: number, fields: ParentFields, otherChildIds: number[]): Promise<void> =>
  save(() => judgesApi.addParent(childId, fields, otherChildIds), `Juge ajouté à la liste : ${personName(fields)}.`);
const editParent = (judge: Judge, fields: ParentFields): Promise<void> =>
  save(() => judgesApi.editParent(judge.id, fields), `Juge modifié : ${personName(fields)}.`);
const editDiplomas = (judge: Judge, qualifications: Schemas["QualificationIn"][]): Promise<void> =>
  save(() => judgesApi.setDiplomas(judge.id, qualifications), `Diplômes modifiés : ${personName(judge)}.`);

const linkChild = (judge: Judge, childId: number, childName: string): Promise<void> =>
  save(() => judgesApi.setChild(judge.id, childId, "linked"), `Enfant lié à ${personName(judge)} : ${childName}.`);
const dismissPossible = (judge: Judge, child: SuggestedChild): Promise<void> =>
  save(
    () => judgesApi.setChild(judge.id, child.user_id, "dismissed"),
    `${personName(child)} ne sera plus proposé pour ${personName(judge)}.`,
  );
const unlinkChild = (judge: Judge, child: JudgeChild): Promise<void> =>
  save(() => judgesApi.setChild(judge.id, child.user_id, "dismissed"), `Enfant délié de ${personName(judge)} : ${personName(child)}.`);
const chooseReference = (judge: Judge, child: JudgeChild): Promise<void> =>
  save(() => judgesApi.setReferenceChild(judge.id, child.user_id), `Adresse de ${personName(judge)} : celle de ${personName(child)}.`);

async function remove(judge: Judge): Promise<void> {
  const ok = await dialogs.confirm({
    title: "Retirer ce juge ?",
    message: `${personName(judge)} ne sera plus dans la liste des juges. ${
      judge.type === "PARENT" ? "Ses coordonnées et qualifications seront effacées." : "Sa fiche adhérent n'est pas modifiée."
    }`,
    confirmLabel: "Retirer",
    variant: "danger",
  });
  if (!ok) {
    return;
  }
  try {
    await judgesApi.remove(judge.id);
    selectedId.value = null;
    toast.show(`✅ Juge retiré de la liste : ${personName(judge)}.`);
    await reload();
  } catch (e) {
    failed(errorText(e));
  }
}

onMounted(reload);

const field = "rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs";
</script>

<template>
  <section data-testid="pane-juges">
    <UiCard class="mb-3">
      <div class="flex flex-wrap items-center justify-between gap-2.5">
        <div class="min-w-0">
          <h3 class="text-sm font-bold">⚖️ Juges de compétition</h3>
          <p class="text-xs text-slate-500" data-testid="judge-count">{{ judges.length }} juge{{ plural(judges.length) }}</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <input
            v-model="filters.search"
            type="search"
            data-testid="judge-search"
            placeholder="Nom…"
            aria-label="Rechercher un juge"
            :class="field"
          />
          <select v-model="filters.discipline" data-testid="judge-discipline" aria-label="Discipline" :class="field">
            <option value="">Toutes les disciplines</option>
            <option v-for="(label, id) in DISCIPLINE_LABEL" :key="id" :value="id">{{ label }}</option>
          </select>
          <select v-model="filters.level" data-testid="judge-level" aria-label="Niveau" :class="field">
            <option value="">Tous les niveaux</option>
            <option v-for="(label, id) in LEVEL_LABEL" :key="id" :value="id">Niveau {{ label }}</option>
          </select>
          <select v-model="filters.validity" data-testid="judge-validity" aria-label="Validité" :class="field">
            <option value="">Valides et expirés</option>
            <option value="valid">Valides</option>
            <option value="expired">Expirés</option>
          </select>
          <UiButton v-if="admin" small data-testid="judge-add" @click="adding = true">+ Ajouter un juge</UiButton>
        </div>
      </div>
    </UiCard>

    <div class="flex flex-col gap-3 lg:flex-row lg:items-start">
      <div class="min-w-0 flex-1">
        <DataTable
          :selected-key="selectedId === null ? undefined : String(selectedId)"
          :on-row-click="(j: Judge) => (selectedId = j.id)"
          :rows="shown"
          :columns="COLUMNS"
          :row-key="(j: Judge) => String(j.id)"
          :sort="{ id: 'name' }"
          :reset-key="filters"
          label="Juges"
          :empty="list ? 'Aucun juge.' : 'Chargement en cours…'"
        >
          <template #cell-name="{ row }">
            <span data-testid="judge-name" class="font-bold text-slate-800">{{ personName(row) }}</span>
            <span v-if="possibleChildren.has(row.id)" data-testid="judge-possible-children" class="block text-xs text-slate-500">
              {{ possibleChildrenLabel(possibleChildren.get(row.id)!.length) }}
            </span>
          </template>
          <template #cell-qualifications="{ row }">
            <div v-for="q in row.qualifications" :key="q.discipline">
              {{ qualificationLabel(q) }}
              <span class="text-slate-500">{{ expiryLabel(q) }}</span>
            </div>
            <span v-if="!row.qualifications.length" class="text-slate-400">{{ noQualification(row) }}</span>
          </template>
          <template #cell-season-competitions="{ row }">
            <span data-testid="judge-season-competitions">{{ row.season_competition_count }}</span>
          </template>
          <template #cell-last-competition="{ row }">
            <span data-testid="judge-last-competition">
              {{ row.last_competition_date ? formatDayText(row.last_competition_date) : "—" }}
            </span>
          </template>
        </DataTable>
        <ParentJudgeStatistics
          class="mt-5"
          :judges="shownParents"
          :loading="!list"
          :search="filters.search"
          :selected-id="selectedId"
          @select="(judgeId) => (selectedId = judgeId)"
        />
        <JudgesToCheck class="mt-2" :judges="toCheck" @select="(judgeId) => (selectedId = judgeId)" />
      </div>
      <JudgePanel
        v-if="selected"
        :key="selected.id"
        class="order-first lg:order-none"
        :judge="selected"
        :possible-children="possibleChildren.get(selected.id) ?? []"
        :admin="admin"
        :saving="saving"
        @close="selectedId = null"
        @edit="edit(selected)"
        @remove="remove(selected)"
        @add-child="addingChild = true"
        @unlink-child="(child) => selected && unlinkChild(selected, child)"
        @choose-reference="(child) => selected && chooseReference(selected, child)"
        @link-possible="(child) => selected && linkChild(selected, child.user_id, personName(child))"
        @dismiss-possible="(child) => selected && dismissPossible(selected, child)"
      />
    </div>

    <JudgeAddDialog v-model:open="adding" :judges="judges" :saving="saving" @add="addMember" @add-parent="addParent" @failed="failed" />
    <JudgeChildDialog
      v-if="selected"
      v-model:open="addingChild"
      :judge="selected"
      :saving="saving"
      @choose="(child) => selected && linkChild(selected, child.user_id, child.name)"
      @failed="failed"
    />
    <UiDialog v-model:open="editing" title="⚖️ Modifier un juge" :wide="!!parentDraft" data-testid="judge-edit-dialog">
      <ParentJudgeForm
        v-if="parentDraft && selected"
        v-model="parentDraft"
        :saving="saving"
        @save="(fields) => selected && editParent(selected, fields)"
        @cancel="editing = false"
      />
      <MemberDiplomasForm
        v-else-if="selected"
        :judge="selected"
        :saving="saving"
        @save="(qualifications) => selected && editDiplomas(selected, qualifications)"
        @cancel="editing = false"
      />
    </UiDialog>
    <UiToast :message="toast.message.value" />
  </section>
</template>
