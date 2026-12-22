<script setup lang="ts">
/* The payment status of a competitor with the amount paid; in orange with the expected price when they differ (still « Payé »). */
import { computed } from "vue";
import UiBadge from "../../../components/ui/UiBadge.vue";
import { paymentBadge, type Participant } from "../competitions";
import { isPaymentMismatch, shortEuros } from "../prices";

// price: what this competitor pays (priceOf)
const props = defineProps<{ participant: Participant; price: number }>();
const status = computed(() => paymentBadge(props.participant.statut_paiement));
</script>

<template>
  <UiBadge
    v-if="isPaymentMismatch(participant, price)"
    color="orange"
    data-testid="payment-badge"
    title="Le montant payé est différent du tarif du compétiteur"
  >
    {{ status.label }} ({{ shortEuros(participant.montant_paye ?? 0) }} sur {{ shortEuros(price) }})
  </UiBadge>
  <UiBadge v-else :color="status.color" data-testid="payment-badge" title="Statut de paiement">
    {{ status.label }}
    <template v-if="participant.montant_paye">({{ participant.montant_paye }} €)</template>
  </UiBadge>
</template>
