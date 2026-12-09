<script lang="ts">
	interface Props {
		position: string;
	}

	let { position }: Props = $props();
</script>

<span class="pos">{position}</span>

<style>
	.pos {
		display: inline-block;
		min-width: 40px;
		text-align: center;
		font-size: var(--t-xs);
		font-weight: 700;
		letter-spacing: 0.04em;
		border: 1px solid var(--line-strong);
		border-radius: var(--r-sm);
		padding: 1px 5px;
	}

	@media (max-width: 760px) {
		.pos {
			min-width: 0;
		}
	}
</style>
