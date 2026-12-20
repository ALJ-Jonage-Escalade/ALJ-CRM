<script setup lang="ts">
/* Adhérents › Juges: the details of one judge. A member's are edited on their record, except the judge diplomas; a
   parent's are their own, with their child's address. The member's name opens their record, as the child's does for a
   parent. Then their children (plans/parent-judge-statistics.md), for an admin those not linked yet to link or dismiss, every competition they are assigned to, by season
   (plans/competition-judges.md), and every one their children entered. */
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import UiButton from "../../components/ui/UiButton.vue";
import UiSidePanel from "../../components/ui/UiSidePanel.vue";
import { formatDayText } from "../../lib/format";
import { shownDiscipline } from "../competitions/competitions";
import {
  expiryLabel,
  matchLabel,
  noQualification,
  personName,
  qualificationLabel,
  recordLink,
  typeLabel,
  type Judge,
  type JudgeChild,
  type SuggestedChild,
} from "./judges";

const props = defineProps<{ judge: Judge; possibleChildren: readonly SuggestedChild[]; admin: boolean; saving: boolean }>();
const emit = defineEmits<{
  edit: [];
  remove: [];
  close: [];
  addChild: [];
  unlinkChild: [child: JudgeChild];
  linkPossible: [child: SuggestedChild];
  dismissPossible: [child: SuggestedChild];
  chooseReference: [child: JudgeChild];
}>();

const open = ref(true);
watch(open, (value) => !value && emit("close"));

const countAll = (seasons: readonly { competitions: readonly unknown[] }[]): number =>
  seasons.reduce((count, group) => count + group.competitions.length, 0);
const competitionCount = computed(() => countAll(props.judge.competitions_by_season));
const childrenCompetitionCount = computed(() => countAll(props.judge.children_competitions_by_season));

/** « · Bloc » after the name; nothing for « Escalade », as on the competition pages. */
const disciplineSuffix = (type: string): string => {
  const discipline = shownDiscipline({ type });
  return discipline && ` · ${discipline}`;
};

const childAction = "cursor-pointer text-xs text-slate-500 underline hover:text-slate-800 disabled:cursor-wait disabled:opacity-60";
const term = "text-[11.5px] font-semibold text-slate-500 uppercase";
</script>

<template>
  <UiSidePanel id="judge-panel" v-model:open="open" :title="`⚖️ ${personName(judge)}`" data-testid="judge-panel">
    <template #title>
      ⚖️
      <span v-if="judge.type === 'PARENT'" class="cursor-help" title="Juge parent, aucune fiche d'adhérent" data-testid="judge-no-record">
        {{ personName(judge) }}
      </span>
      <RouterLink v-else :to="recordLink(judge)" class="text-accent" title="Ouvrir la fiche adhérent" data-testid="judge-record">
        {{ personName(judge) }}
      </RouterLink>
    </template>
    <dl class="flex flex-col gap-2.5 text-[13px]">
      <div>
        <dt :class="term">Type</dt>
        <dd v-if="judge.type === 'PARENT'">
          Parent de
          <RouterLink :to="recordLink(judge)" class="text-accent" title="Ouvrir la fiche de l'enfant" data-testid="judge-record">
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
      <div data-testid="judge-children">
        <dt :class="term">Enfants</dt>
        <dd v-for="child in judge.children" :key="child.user_id" class="flex flex-wrap items-center gap-x-2" data-testid="judge-child">
          <RouterLink :to="recordLink(child)" class="text-accent" title="Ouvrir la fiche de l'enfant">{{ personName(child) }}</RouterLink>
          <span v-if="child.is_reference" class="text-xs text-slate-500" title="L'adresse du juge est celle de cet enfant">adresse</span>
          <template v-else-if="admin">
            <button
              v-if="judge.type === 'PARENT'"
              type="button"
              data-testid="child-reference"
              title="Prendre l'adresse de cet enfant pour le juge"
              :disabled="saving"
              :class="childAction"
              @click="emit('chooseReference', child)"
            >
              Utiliser son adresse
            </button>
            <button type="button" data-testid="child-unlink" :disabled="saving" :class="childAction" @click="emit('unlinkChild', child)">
              Délier
            </button>
          </template>
        </dd>
        <dd v-if="!judge.children.length" class="text-slate-500">Aucun enfant lié</dd>
        <dd
          v-for="child in possibleChildren"
          :key="`possible-${child.user_id}`"
          class="flex flex-wrap items-center gap-x-2"
          data-testid="possible-child"
        >
          <span>
            Enfant possible :
            <RouterLink :to="recordLink(child)" class="text-accent" title="Ouvrir la fiche de l'enfant">{{ personName(child) }}</RouterLink>
            <span class="text-slate-500" data-match>&nbsp;({{ matchLabel(child) }})</span>
          </span>
          <button
            type="button"
            data-testid="possible-child-link"
            :disabled="saving"
            :class="childAction"
            @click="emit('linkPossible', child)"
          >
            Lier
          </button>
          <button
            type="button"
            data-testid="possible-child-dismiss"
            title="Ne plus proposer cet enfant pour ce juge"
            :disabled="saving"
            :class="childAction"
            @click="emit('dismissPossible', child)"
          >
            Ignorer
          </button>
        </dd>
        <dd v-if="admin" class="mt-1">
          <UiButton small variant="muted" data-testid="child-add" @click="emit('addChild')">+ Ajouter un enfant</UiButton>
        </dd>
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
      <div v-if="judge.children.length" data-testid="judge-children-competitions">
        <dt :class="term">Compétitions des enfants ({{ childrenCompetitionCount }})</dt>
        <dd v-for="group in judge.children_competitions_by_season" :key="group.season" class="mt-1">
          <p class="font-semibold" data-testid="judge-children-season">{{ group.season }} · {{ group.competitions.length }}</p>
          <ul>
            <li v-for="competition in group.competitions" :key="competition.id" data-testid="judge-children-competition">
              {{ competition.date ? formatDayText(competition.date) : "date inconnue" }} ·
              <RouterLink :to="`/bureau/competitions?id=${competition.id}`" class="text-accent">{{ competition.name }}</RouterLink>
              {{ disciplineSuffix(competition.discipline) }}
              <span class="block text-slate-500">
                {{ competition.children.join(", ") }} · {{ competition.judged ? "jugée" : "non jugée" }}
              </span>
            </li>
          </ul>
        </dd>
        <dd v-if="!childrenCompetitionCount" class="text-slate-500">Aucune compétition</dd>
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
