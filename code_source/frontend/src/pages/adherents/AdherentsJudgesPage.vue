<script setup lang="ts">
/* Adhérents › Juges: the club's competition judges (plans/judges.md). Coaches read; admins add and remove them. Their
   details and diplomas are those of the member record (FFME import), which their name opens. */
import { computed, inject, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import DataTable from "../../components/DataTable.vue";
import type { DataColumn } from "../../components/dataTable";
import UiButton from "../../components/ui/UiButton.vue";
import UiCard from "../../components/ui/UiCard.vue";
import UiToast from "../../components/ui/UiToast.vue";
import { AUTH_KEY } from "../../composables/auth";
import { dialogs } from "../../composables/dialogs";
import { useToast } from "../../composables/toast";
import { CLIENT_KEY, errorText, type Schemas } from "../../lib/client";
import { plural } from "../../lib/text";
import { createJudgesApi } from "../../services/judges";
import JudgeAddDialog from "./JudgeAddDialog.vue";
import JudgePanel from "./JudgePanel.vue";
import {
  DISCIPLINE_LABEL,
  LEVEL_LABEL,
  NO_DIPLOMA,
  personName,
  qualificationLabel,
  shownJudges,
  type Judge,
  type JudgeFilters,
} from "./judges";

const judgesApi = createJudgesApi(inject(CLIENT_KEY)!);
const auth = inject(AUTH_KEY)!;
const toast = useToast();

const isAdmin = computed(() => auth.state.value.status === "signedIn" && auth.state.value.role === "admin");
const list = ref<Schemas["JudgeList"] | null>(null);
const judges = computed(() => list.value?.judges ?? []);
const suggestions = computed(() => (isAdmin.value ? (list.value?.suggestions ?? []) : []));
const filters = ref<JudgeFilters>({ search: "", discipline: "", level: "" });
const shown = computed(() => shownJudges(judges.value, filters.value));
const adding = ref(false);
// The judge whose panel is open: their id, so the panel follows the reloaded list
const selectedId = ref<number | null>(null);
const selected = computed(() => judges.value.find((j) => j.id === selectedId.value) ?? null);

const COLUMNS: DataColumn<Judge>[] = [
  { id: "name", label: "Nom", value: personName },
  { id: "qualifications", label: "Qualifications", value: (j) => j.qualifications.map(qualificationLabel).join(", ") },
  { id: "email", label: "E-mail", value: (j) => j.email },
  { id: "phone", label: "Téléphone", value: (j) => j.phone, fixed: true, class: "whitespace-nowrap" },
];
const recordLink = (j: Judge): string => `/bureau/adherents?${new URLSearchParams({ id: String(j.user_id), saison: j.season })}`;

const failed = (message: string): void => toast.show(`❌ ${message}`, 8000);

async function reload(): Promise<void> {
  try {
    list.value = await judgesApi.list();
  } catch (e) {
    failed(`Juges illisibles : ${errorText(e)}`);
  }
}

async function add(member: { user_id: number; name: string }): Promise<void> {
  try {
    await judgesApi.addMember(member.user_id);
    adding.value = false;
    toast.show(`✅ Juge ajouté à la liste : ${member.name}.`);
    await reload();
  } catch (e) {
    failed(errorText(e));
  }
}

async function remove(judge: Judge): Promise<void> {
  const ok = await dialogs.confirm({
    title: "Retirer ce juge ?",
    message: `${personName(judge)} ne sera plus dans la liste des juges. Sa fiche adhérent n'est pas modifiée.`,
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
          <UiButton v-if="isAdmin" small data-testid="judge-add" @click="adding = true">+ Ajouter un juge</UiButton>
        </div>
      </div>
    </UiCard>

    <UiCard v-if="suggestions.length" class="mb-3" data-testid="judge-suggestions">
      <p class="text-xs text-slate-600">
        ℹ️ Diplôme de juge dans le fichier FFME, mais absent{{ plural(suggestions.length) }} de la liste :
      </p>
      <ul class="mt-2 flex flex-wrap gap-2">
        <li v-for="s in suggestions" :key="s.user_id">
          <UiButton small variant="muted" data-testid="judge-suggestion" @click="add({ user_id: s.user_id, name: personName(s) })">
            + {{ personName(s) }}
          </UiButton>
        </li>
      </ul>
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
            <RouterLink
              :to="recordLink(row)"
              data-testid="judge-name"
              class="font-bold text-slate-800 no-underline hover:text-accent hover:underline"
              title="Ouvrir la fiche adhérent"
            >
              {{ personName(row) }}
            </RouterLink>
          </template>
          <template #cell-qualifications="{ row }">
            <div v-for="q in row.qualifications" :key="q.discipline">{{ qualificationLabel(q) }}</div>
            <span v-if="!row.qualifications.length" class="text-slate-400">{{ NO_DIPLOMA }}</span>
          </template>
          <template #cell-email="{ row }">
            <a v-if="row.email" :href="`mailto:${row.email}`" class="text-accent">{{ row.email }}</a>
            <span v-else class="text-slate-400">—</span>
          </template>
          <template #cell-phone="{ row }">{{ row.phone || "—" }}</template>
        </DataTable>
      </div>
      <JudgePanel
        v-if="selected"
        :key="selected.id"
        class="order-first lg:order-none"
        :judge="selected"
        :admin="isAdmin"
        :record-link="recordLink(selected)"
        @close="selectedId = null"
        @remove="remove(selected)"
      />
    </div>

    <JudgeAddDialog v-model:open="adding" :judges="judges" @add="add" @failed="failed" />
    <UiToast :message="toast.message.value" />
  </section>
</template>
