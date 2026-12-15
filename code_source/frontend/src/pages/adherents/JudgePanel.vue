<script setup lang="ts">
/* Adhérents › Juges: the details of one judge. A member's are edited on their record, except the judge diplomas; a
   parent's are their own, with their child's address. The member's name opens their record, as the child's does for a
   parent. Then every competition they are assigned to, by season (plans/competition-judges.md). */
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import UiButton from "../../components/ui/UiButton.vue";
import UiSidePanel from "../../components/ui/UiSidePanel.vue";
import { formatDayText } from "../../lib/format";
import { shownDiscipline } from "../competitions/competitions";
import { expiryLabel, noQualification, personName, qualificationLabel, typeLabel, type Judge } from "./judges";

const props = defineProps<{ judge: Judge; admin: boolean; recordLink: string }>();
const emit = defineEmits<{ edit: []; remove: []; close: [] }>();

const open = ref(true);
watch(open, (value) => !value && emit("close"));

const competitionCount = computed(() => props.judge.competitions_by_season.reduce((count, group) => count + group.competitions.length, 0));

/** « · Bloc » after the name; nothing for « Escalade », as on the competition pages. */
const disciplineSuffix = (type: string): string => {
  const discipline = shownDiscipline({ type });
  return discipline && ` · ${discipline}`;
};

const term = "text-[11.5px] font-semibold text-slate-500 uppercase";
</script>

<template>
  <UiSidePanel id="judge-panel" v-model:open="open" :title="`⚖️ ${personName(judge)}`" data-testid="judge-panel">
    <template #title>
      ⚖️
      <span v-if="judge.type === 'PARENT'" class="cursor-help" title="Juge parent, aucune fiche d'adhérent" data-testid="judge-no-record">
        {{ personName(judge) }}
      </span>
      <RouterLink v-else :to="recordLink" class="text-accent" title="Ouvrir la fiche adhérent" data-testid="judge-record">
        {{ personName(judge) }}
      </RouterLink>
    </template>
    <dl class="flex flex-col gap-2.5 text-[13px]">
      <div>
        <dt :class="term">Type</dt>
        <dd v-if="judge.type === 'PARENT'">
          Parent de
          <RouterLink :to="recordLink" class="text-accent" title="Ouvrir la fiche de l'enfant" data-testid="judge-record">
            {{ judge.child_name }}
          </RouterLink>
        </dd>
        <dd v-else>{{ typeLabel(judge) }}</dd>
      </div>
      <div>
        <dt :class="term">Qualifications</dt>
        <dd v-for="q in judge.qualifications" :key="q.discipline">
          {{ qualificationLabel(q) }}
          <span class="text-slate-500">{{ expiryLabel(q) }}</span>
        </dd>
        <dd v-if="!judge.qualifications.length" class="text-slate-500">{{ noQualification(judge) }}</dd>
      </div>
      <div>
        <dt :class="term">E-mail</dt>
        <dd>
          <a v-if="judge.email" :href="`mailto:${judge.email}`" class="text-accent">{{ judge.email }}</a>
          <template v-else>—</template>
        </dd>
      </div>
      <div>
        <dt :class="term">Téléphone</dt>
        <dd>{{ judge.phone || "—" }}</dd>
      </div>
      <div>
        <dt :class="term">N° de licence</dt>
        <dd>{{ judge.licence || "—" }}</dd>
      </div>
      <div>
        <dt :class="term">Adresse</dt>
        <dd>{{ judge.address || "—" }}</dd>
      </div>
      <div data-testid="judge-competitions">
        <dt :class="term">Compétitions ({{ competitionCount }})</dt>
        <dd v-for="group in judge.competitions_by_season" :key="group.season" class="mt-1">
          <p class="font-semibold" data-testid="judge-season">{{ group.season }} · {{ group.competitions.length }}</p>
          <ul>
            <li v-for="competition in group.competitions" :key="competition.id" data-testid="judge-competition">
              {{ competition.date ? formatDayText(competition.date) : "date inconnue" }} ·
              <RouterLink :to="`/bureau/competitions?id=${competition.id}`" class="text-accent">{{ competition.name }}</RouterLink>
              {{ disciplineSuffix(competition.discipline) }}
            </li>
          </ul>
        </dd>
        <dd v-if="!competitionCount" class="text-slate-500">Aucune compétition</dd>
      </div>
    </dl>
    <div v-if="admin" class="mt-3 flex gap-2">
      <UiButton small variant="muted" data-testid="judge-edit" @click="emit('edit')">
        {{ judge.type === "PARENT" ? "✏️ Modifier" : "✏️ Modifier les diplômes" }}
      </UiButton>
      <UiButton small variant="danger" data-testid="judge-remove" @click="emit('remove')">Retirer de la liste</UiButton>
    </div>
  </UiSidePanel>
</template>
