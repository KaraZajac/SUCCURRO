.PHONY: help places build meta verify conformance install-hooks site site-dev suppress links refresh-again refresh-home

MODULES = findtreatment summermeals hrsa headstart hud bmlt nami pflag feedingamerica ndbn \
          mutualaidhub littlefreepantry va tsml nnedv lsc mha clubhouse ccusa eoir liheap fdpir wic lifeline988 centerlink dbsa compassionatefriends lllusa thearc afsp alz smallchapters teamrwb dvcoalitions warmlines afspgroups cvso lawhelpny rhy fvpsa discovered cils orr peerrespites sage standwithtrans lgbtqseed gamblersanon naranon oa debtorsanon gamanon aca oiaa salvationarmy mssociety psi lscoffices taps stateveterans foodbanklocators ihs nafc bgca \
          smart lifering lsa njhsa cap corrections

help: ## list targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

# These turn some of GitHub's runners away, but answer an ordinary connection. So the
# refresh asks them twice a month; what it cannot read keeps its records and old dates.
AGAIN_MODULES = tsml hrsa mha clubhouse lllusa gamblersanon psi

refresh-again: ## re-pull the sources that turn GitHub away now and then
	@for m in $(AGAIN_MODULES) "cvso nd tn wi" "dvcoalitions ky md nc wv wy"; do \
	  echo "== $$m"; python3 -m pipeline.$$m --force || echo "::warning::$$m failed"; done
	python3 -m pipeline.reconcile
	python3 -m pipeline.enrich
	python3 -m pipeline.meta

refresh-home: refresh-again verify ## the same at home, where they answer; then commit data/

links: ## ask every listed website whether it is still the organization's
	python3 -m pipeline.links

places: ## build the national place registry from Census gazetteer
	python3 -m pipeline.places

build: ## run every source module, then reconcile, enrich, recount meta
	@for m in $(MODULES); do echo "== $$m"; python3 -m pipeline.$$m || exit 1; done
	python3 -m pipeline.nsumhss
	python3 -m pipeline.reconcile
	python3 -m pipeline.enrich
	python3 -m pipeline.meta

meta: ## recount data/meta.yaml
	python3 -m pipeline.meta

reconcile: ## cross-source dedup by layered precedence
	python3 -m pipeline.reconcile

modules: ## print the module list (used by the refresh workflow)
	@echo $(MODULES)

verify: ## full validation gate: schema conformance + referential integrity + freshness
	python3 -m pipeline.validate

conformance: ## JSON Schema conformance only
	python3 -m pipeline.validate --conformance-only

suppress: ## scrub contact values on the removal denylist from data/ (ARGS=--check)
	python3 -m pipeline.suppress $(ARGS)

install-hooks: ## enable the pre-commit gate on data/ changes
	git config core.hooksPath .githooks

site: ## build the static site
	cd site && npm run build

site-dev: ## run the site dev server
	cd site && npm run dev

archive: ## add Wayback archive_url to source records (--save via ARGS)
	python3 -m pipeline.archive $(ARGS)

release: ## build the citable release bundle (JSONL + HSDS + stats + checksums)
	python3 publish/export_release.py $(ARGS)
