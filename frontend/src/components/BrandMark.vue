<template>
  <!--
    品牌标记：校样上被朱笔圈住的一行原文，牵出一条关系线到一个朱色节点。
    这是系统唯一的题材事实（每条结果都钉回原文某句），不是通用 AI 符号。
    尺寸由引用处的 class 决定；墨线用 currentColor，朱笔取全站品牌色。
  -->
  <svg viewBox="0 0 32 32" fill="none" aria-hidden="true" focusable="false">
    <path
      d="M5 9h12M5 15h8M5 21h11"
      class="bm-text"
      stroke="currentColor"
      stroke-width="1.6"
      stroke-linecap="round"
    />
    <ellipse class="bm-ring" cx="10" cy="15" rx="6.2" ry="4.4" stroke-width="1.6" />
    <path class="bm-lead" d="M16.2 15h8.4" stroke-width="1.6" stroke-linecap="round" />
    <circle class="bm-node" cx="26.4" cy="15" r="3" />
  </svg>
</template>

<style scoped>
svg { display: block; flex: none; }
.bm-text { opacity: 0.44; }
.bm-ring, .bm-lead { stroke: var(--brand-red, #a8322a); }
.bm-node { fill: var(--brand-red, #a8322a); }
</style>
