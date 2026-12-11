<script setup lang="ts">
/* Adhérents › Juges: the judge diplomas of a member (admin), typed while the FFME file does not have them yet: they are
   written over the imported ones, and the next import replaces them. */
import { ref } from "vue";
import UiButton from "../../components/ui/UiButton.vue";
import UiDialogActions from "../../components/ui/UiDialogActions.vue";
import type { Schemas } from "../../lib/client";
import { DISCIPLINE_LABEL, DISCIPLINES, LEVEL_LABEL, type Discipline, type Judge, type Level } from "./judges";

const props = defineProps<{ judge: Judge; saving: boolean }>();
const emit = defineEmits<{ save: [qualifications: Schemas["QualificationIn"][]]; cancel: [] }>();

// An empty level: no diploma in this discipline
const levelOf = (discipline: Discipline): Level | "" => props.judge.qualifications.find((q) => q.discipline === discipline)?.level ?? "";
const levels = ref<Record<Discipline, Level | "">>({ bloc: levelOf("bloc"), difficulte: levelOf("difficulte") });

function submit(): void {
  emit(
    "save",
    DISCIPLINES.flatMap((discipline) => {
      const level = levels.value[discipline];
      return level ? [{ discipline, level }] : [];
    }),
  );
}
</script>

<template>
  <form class="flex flex-col gap-3" data-testid="diplomas-form" @submit.prevent="submit">
    <div v-for="d in DISCIPLINES" :key="d">
      <label :for="`diploma-${d}`" class="mb-1 block text-[11.5px] font-semibold text-slate-500 uppercase">
        Juge de {{ DISCIPLINE_LABEL[d] }}
      </label>
      <select
        :id="`diploma-${d}`"
        v-model="levels[d]"
        :data-testid="`diploma-${d}`"
        class="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-[13px]"
      >
        <option value="">Non</option>
        <option v-for="(text, id) in LEVEL_LABEL" :key="id" :value="id">Niveau {{ text }}</option>
      </select>
    </div>
    <p class="text-xs text-slate-500">
      À saisir quand le fichier FFME n'est pas encore à jour : le prochain import FFME remplacera ces diplômes par ceux du fichier.
    </p>
    <UiDialogActions>
      <UiButton variant="muted" @click="emit('cancel')">Annuler</UiButton>
      <UiButton type="submit" data-testid="diplomas-save" :busy="saving && 'Enregistrement…'">💾 Enregistrer</UiButton>
    </UiDialogActions>
  </form>
</template>
