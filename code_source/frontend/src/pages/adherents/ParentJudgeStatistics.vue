<script setup lang="ts">
/* Adhérents › Juges: the judges with children in the club, the competitions they judged this season against those their
   children entered (plans/parent-judge-statistics.md). */
import DataTable from "../../components/DataTable.vue";
import type { DataColumn } from "../../components/dataTable";
import { competitionGap, gapLabel, personName, type Judge } from "./judges";

defineProps<{ judges: readonly Judge[]; loading: boolean; search: string; selectedId: number | null }>();
const emit = defineEmits<{ select: [judgeId: number] }>();

const COLUMNS: DataColumn<Judge>[] = [
  { id: "name", label: "Nom", value: personName },
  { id: "children", label: "Enfants", value: (j) => j.children.map((child) => child.first_name).join(", ") },
  {
    id: "judged",
    label: "Compét. jugées",
    title: "Compétitions jugées cette saison, à venir comprises, avec ou sans leurs enfants",
    value: (j) => j.season_competition_count,
    descFirst: true,
  },
  {
    id: "entered",
    label: "Compét. des enfants",
    title: "Compétitions où au moins un enfant est sélectionné, à venir comprises",
    value: (j) => j.season_children_competition_count,
    descFirst: true,
  },
  { id: "gap", label: "Écart", title: "Compétitions jugées moins compétitions des enfants", value: competitionGap },
];
</script>

<template>
  <section data-testid="parent-judge-statistics">
    <h3 class="text-sm font-bold">Statistiques des juges parents</h3>
    <p class="mb-2 text-xs text-slate-500">Saison en cours, juges ayant des enfants au club</p>
    <DataTable
      :selected-key="selectedId === null ? undefined : String(selectedId)"
      :on-row-click="(j: Judge) => emit('select', j.id)"
      :rows="judges"
      :columns="COLUMNS"
      :row-key="(j: Judge) => String(j.id)"
      :sort="{ id: 'gap' }"
      :reset-key="search"
      label="Statistiques des juges parents"
      :empty="loading ? 'Chargement en cours…' : 'Aucun juge avec des enfants.'"
    >
      <template #cell-name="{ row }">
        <span data-testid="parent-judge-row" class="font-bold text-slate-800">{{ personName(row) }}</span>
        <span v-if="row.shares_children_with.length" class="text-slate-500">&nbsp;(avec {{ row.shares_children_with.join(", ") }})</span>
      </template>
      <template #cell-gap="{ row }">{{ gapLabel(row) }}</template>
    </DataTable>
  </section>
</template>
