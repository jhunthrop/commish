<script lang="ts">
	import type { Snippet } from 'svelte';
	import { resolve } from '$app/paths';
	import Shell from '#lib/ui/Shell.svelte';
	import { DRAFT } from './words.ts';

	/** The NFL mock draft's shell (Lane 323): no fantasy scoring switch, the lit rail item named
	 * "NFL mock draft" and opening the draft's own setup, on every draft page. */
	interface Props {
		tail?: Snippet;
		children: Snippet;
	}

	let { tail, children }: Props = $props();
</script>

<Shell
	title={DRAFT.section}
	active="mock"
	formatFree
	railOwn={{ label: DRAFT.section, href: resolve('/nfl-draft') }}
	{tail}
>
	{@render children()}
</Shell>
