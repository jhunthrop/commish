<script lang="ts">
	import { NEED_WORDS } from './words.ts';
	import type { NeedLevel } from './types.ts';

	interface Props {
		/** The club's need at the position, or null where it names none. */
		level: NeedLevel | null;
		/** The words in the badge: the level by default, a position in the team's needs list. */
		text?: string;
	}

	let { level, text }: Props = $props();
</script>

{#if level !== null}
	<span class="need {level}">{text ?? NEED_WORDS[level]}</span>
{/if}

<style>
	.need {
		display: inline-block;
		font-size: var(--t-xs);
		font-weight: 700;
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		border-radius: var(--r-pill);
		padding: 2px 8px;
		white-space: nowrap;
	}

	.high {
		background: var(--gain-bg);
		color: var(--gain-ink);
	}

	.medium {
		background: var(--surface-2);
		color: var(--ink-2);
	}

	.low {
		color: var(--ink-3);
	}
</style>
