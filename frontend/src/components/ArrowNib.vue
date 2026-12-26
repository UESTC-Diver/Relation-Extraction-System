<script setup>
defineProps({
  dir: { type: String, default: 'right' },
  size: { type: [Number, String], default: 18 },
})
</script>

<template>
  <svg
    class="arrow-nib"
    :class="`arrow-nib--${dir}`"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    aria-hidden="true"
    focusable="false"
  >
    <template v-if="dir === 'right'">
      <path d="M2.8 12.9c5.4-1.6 11-2.1 18.2-1.7" />
      <path d="M15.2 5.9c1.9 2 3.4 4 5.4 5.4-2 1.4-3.7 3.5-5.2 5.9" />
    </template>
    <template v-else-if="dir === 'down'">
      <path d="M12.6 3c-1.1 5.2-1.4 11 .1 17.4" />
      <path d="M6.4 14.4c1.9 1.8 3.7 3.4 6.2 5.6 2-2.3 4.2-4.2 6.1-5.6" />
    </template>
    <template v-else>
      <path d="M21.2 12.9c-5.4-1.6-11-2.1-18.2-1.7" />
      <path d="M8.8 5.9c-1.9 2-3.4 4-5.4 5.4 2 1.4 3.7 3.5 5.2 5.9" />
    </template>
  </svg>
</template>

<style scoped>
.arrow-nib {
  display: inline-block;
  flex: none;
  vertical-align: -0.16em;
  overflow: visible;
  transition: transform 0.42s cubic-bezier(0.22, 1, 0.36, 1);
}
.arrow-nib path {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
  vector-effect: non-scaling-stroke;
}
</style>
