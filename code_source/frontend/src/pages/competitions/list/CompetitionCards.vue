<script setup lang="ts">
/* The cards view of the competition list (archived ones in it once the « Archivées » chip is on). */
import type { Competition } from "../competitions";
import CompetitionCard from "./CompetitionCard.vue";

defineProps<{
  competitions: readonly Competition[];
  /** Archived ones matching the filters, hidden or not (the empty list says so) */
  archivedCount: number;
  /** The list is loaded (else the page says why it is empty) */
  loaded: boolean;
  /** A filter hides competitions */
  filtered: boolean;
  selectedId: Competition["id"] | undefined;
}>();
</script>

<template>
  <ul class="flex flex-col gap-2">
    <li v-if="loaded && !competitions.length" class="rounded-xl border border-slate-200 bg-white px-4 py-6 text-center text-slate-500">
      {{
        filtered
          ? "Aucune compétition correspondante."
          : archivedCount
            ? "Aucune compétition en cours : toutes sont archivées."
            : "Aucune compétition enregistrée."
      }}
    </li>
    <li v-for="competition in competitions" :key="competition.id">
      <CompetitionCard :competition="competition" :selected="selectedId === competition.id" />
    </li>
  </ul>
</template>
