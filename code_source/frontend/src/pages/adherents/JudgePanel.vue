<script setup lang="ts">
/* Adhérents › Juges: the details of one judge. They are the member's: edited on their record, not here. */
import { ref, watch } from "vue";
import { RouterLink } from "vue-router";
import UiButton from "../../components/ui/UiButton.vue";
import UiSidePanel from "../../components/ui/UiSidePanel.vue";
import { NO_DIPLOMA, personName, qualificationLabel, type Judge } from "./judges";

defineProps<{ judge: Judge; admin: boolean; recordLink: string }>();
const emit = defineEmits<{ remove: []; close: [] }>();

const open = ref(true);
watch(open, (value) => !value && emit("close"));

const term = "text-[11.5px] font-semibold text-slate-500 uppercase";
</script>

<template>
  <UiSidePanel id="judge-panel" v-model:open="open" :title="`⚖️ ${personName(judge)}`" data-testid="judge-panel">
    <dl class="flex flex-col gap-2.5 text-[13px]">
      <div>
        <dt :class="term">Qualifications</dt>
        <dd v-for="q in judge.qualifications" :key="q.discipline">{{ qualificationLabel(q) }}</dd>
        <dd v-if="!judge.qualifications.length" class="text-slate-500">{{ NO_DIPLOMA }}</dd>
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
    </dl>
    <p class="mt-3 text-xs">
      <RouterLink :to="recordLink" class="text-accent" data-testid="judge-record">Ouvrir la fiche adhérent</RouterLink>
    </p>
    <UiButton v-if="admin" class="mt-3" small variant="danger" data-testid="judge-remove" @click="emit('remove')">
      Retirer de la liste
    </UiButton>
  </UiSidePanel>
</template>
