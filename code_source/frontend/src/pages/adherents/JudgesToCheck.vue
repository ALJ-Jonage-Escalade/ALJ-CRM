<script setup lang="ts">
/* Adhérents › Juges: the judges who may have a child not linked yet (admin), a line that opens their list. A member judge
   without any link is not in the statistics table: they would go unnoticed. */
import { ref } from "vue";
import UiDialog from "../../components/ui/UiDialog.vue";
import { plural } from "../../lib/text";
import { personName, possibleChildrenLabel, type Judge, type SuggestedChild } from "./judges";

defineProps<{ judges: readonly { judge: Judge; children: readonly SuggestedChild[] }[] }>();
const emit = defineEmits<{ select: [judgeId: number] }>();

const open = ref(false);
function select(judge: Judge): void {
  open.value = false;
  emit("select", judge.id);
}
</script>

<template>
  <div>
    <button
      v-if="judges.length"
      type="button"
      data-testid="judges-to-check"
      class="cursor-pointer text-xs text-accent underline"
      @click="open = true"
    >
      {{ judges.length }} juge{{ plural(judges.length) }} {{ plural(judges.length, "ont", "a") }} des enfants possibles à vérifier
    </button>
    <UiDialog v-model:open="open" title="⚖️ Enfants possibles à vérifier" data-testid="judges-to-check-dialog">
      <ul class="rounded-lg border border-slate-200">
        <li v-for="{ judge, children } in judges" :key="judge.id">
          <button
            type="button"
            data-testid="judge-to-check"
            class="w-full cursor-pointer px-2.5 py-1.5 text-left text-[13px] hover:bg-slate-50"
            @click="select(judge)"
          >
            {{ personName(judge) }}
            <span class="text-slate-500">· {{ possibleChildrenLabel(children.length) }}</span>
          </button>
        </li>
      </ul>
    </UiDialog>
  </div>
</template>
