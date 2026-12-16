KLIN_ROOT ?= ../klin
KLINC ?= $(KLIN_ROOT)/klinc
BUILD ?= build
INCLUDES := -I . -I $(KLIN_ROOT)
MODULES := $(wildcard ml/*.kln ports/*.kln routes/*.kln transformer/*.kln $(KLIN_ROOT)/std/*.kln)
PORT_APPS := $(addprefix $(BUILD)/,train evaluate predict)
ROUTE_APPS := $(addprefix $(BUILD)/,train_routes evaluate_routes trace)
PORT_TESTS := $(addprefix $(BUILD)/tests/,unit gradient weights)
ROUTE_TESTS := $(addprefix $(BUILD)/tests/,routes route_gradient)

.PHONY: all train evaluate demo test ports-test benchmark clean
.PHONY: routes-train routes-evaluate routes-demo routes-test routes-benchmark
all: $(PORT_APPS) $(ROUTE_APPS) gis $(BUILD)/evaluate_candidate lang recovery

$(KLIN_ROOT)/klinc:
	$(MAKE) -C $(KLIN_ROOT) klinc

$(BUILD)/%: %.kln $(MODULES) $(KLINC) Makefile
	@mkdir -p $(@D)
	$(KLINC) $(INCLUDES) -release $< -o $@.s
	$(CC) $@.s -lm -o $@

$(BUILD)/debug/%: %.kln $(MODULES) $(KLINC) Makefile
	@mkdir -p $(@D)
	$(KLINC) $(INCLUDES) $< -o $@.s
	$(CC) $@.s -lm -o $@

train: $(BUILD)/train
	@mkdir -p models
	$(BUILD)/train

evaluate: $(BUILD)/evaluate
	$(BUILD)/evaluate

demo: $(BUILD)/predict
	@printf 'A 3 B 1 C 4 D 2 port B\n' | $(BUILD)/predict

test: ports-test routes-test gis-test ops-test lang-test dialog-test english-test context-test graph-test workflow-test plans-test recovery-test community-check

ports-test: $(PORT_APPS) $(PORT_TESTS) $(BUILD)/debug/tests/unit $(BUILD)/debug/tests/weights $(BUILD)/debug/tests/gradient
	@sh tests/run.sh "$(abspath $(BUILD))" test

benchmark: $(PORT_APPS)
	@sh tests/run.sh "$(abspath $(BUILD))" benchmark

routes-train: $(BUILD)/train_routes
	@mkdir -p models
	$(BUILD)/train_routes

routes-evaluate: $(BUILD)/evaluate_routes
	$(BUILD)/evaluate_routes

routes-demo: $(BUILD)/trace
	@printf '1 31845672 53278146\n' | $(BUILD)/trace
	@printf '1 31845672 53-78146\n' | $(BUILD)/trace
	@printf '1 31845672 53278146 87654321 28174635\n' | $(BUILD)/trace

routes-test: $(ROUTE_APPS) $(ROUTE_TESTS) $(BUILD)/debug/tests/routes $(BUILD)/debug/tests/route_gradient
	@sh tests/run.sh "$(abspath $(BUILD))" routes-test

routes-benchmark: $(ROUTE_APPS)
	@sh tests/run.sh "$(abspath $(BUILD))" routes-benchmark

clean:
	rm -rf build

PYTHON ?= python3
GIS := $(BUILD)/transport
GIS_ML := $(addprefix $(BUILD)/,train_splices evaluate_splices)
GIS_CMD = KLIN_GIS_BIN="$(abspath $(GIS))" $(PYTHON) tools/gis.py examples/transport

.PHONY: gis gis-demo gis-review gis-train gis-evaluate gis-test gis-benchmark
gis: $(GIS) $(GIS_ML)

$(GIS) $(GIS_ML) $(BUILD)/debug/transport: $(wildcard gis/*.kln)

gis-demo: $(GIS)
	@$(GIS_CMD) audit
	@$(GIS_CMD) closure J1
	@$(GIS_CMD) corridors CA CB
	@$(GIS_CMD) trace CA T1a 501
	@$(GIS_CMD) trace CA T1a 97
	@$(GIS_CMD) trace CC T2a 49 --geojson "$(BUILD)/branches.geojson"

gis-review: $(GIS)
	@$(GIS_CMD) review J1

gis-train: $(BUILD)/train_splices
	@mkdir -p models
	$(BUILD)/train_splices

gis-evaluate: $(BUILD)/evaluate_splices
	$(BUILD)/evaluate_splices

gis-test: gis $(BUILD)/debug/transport
	@$(PYTHON) tests/transport.py "$(abspath $(BUILD))"

gis-benchmark: $(GIS)
	@$(PYTHON) tests/transport.py "$(abspath $(BUILD))" benchmark

.PHONY: gis-map
gis-map: $(GIS)
	@KLIN_GIS_BIN="$(abspath $(GIS))" $(PYTHON) tools/explorer.py reports/transport.html

OPS_CMD = KLIN_GIS_BIN="$(abspath $(GIS))" $(PYTHON) tools/ops.py examples/resilience
.PHONY: ops-demo ops-test ops-train ops-evaluate ops-map
$(BUILD)/evaluate_candidate: $(wildcard gis/*.kln)
ops-demo: $(GIS)
	@$(OPS_CMD) outage trench:TR01 --geojson "$(BUILD)/outage.geojson"
	@$(OPS_CMD) backup TRUNK-A trench:TR01 --geojson "$(BUILD)/backup.geojson"
	@$(OPS_CMD) restore trench:TR01
	@$(OPS_CMD) capacity B1b
	@$(OPS_CMD) field

ops-train: $(GIS)
	@$(OPS_CMD) learn

ops-evaluate: $(GIS) $(BUILD)/evaluate_candidate $(BUILD)/evaluate_splices
	@$(OPS_CMD) evaluate
	@echo 'v3 synthetic'
	@$(BUILD)/evaluate_splices
	@echo 'v4 synthetic'
	@$(BUILD)/evaluate_candidate

ops-test: $(GIS) $(BUILD)/debug/transport $(BUILD)/evaluate_candidate
	@$(PYTHON) tests/resilience.py "$(abspath $(BUILD))"

ops-map: $(GIS)
	@KLIN_GIS_BIN="$(abspath $(GIS))" $(PYTHON) tools/ops_report.py reports/resilience.html

.PHONY: ops-benchmark
ops-benchmark: $(GIS)
	@$(PYTHON) tests/ops_benchmark.py "$(abspath $(BUILD))"

LANG_APPS := $(addprefix $(BUILD)/,train_language language_cli)
LANG_TESTS := $(addprefix $(BUILD)/,tests/language debug/tests/language debug/language_cli)
LANG_RUN = KLIN_LANG_BIN="$(abspath $(BUILD))" KLIN_GIS_BIN="$(abspath $(GIS))" KLIN_GRAPH_BIN="$(abspath $(BUILD)/graph_splices)" $(PYTHON)
.PHONY: lang lang-train lang-evaluate lang-demo ask lang-test lang-benchmark
$(LANG_APPS) $(LANG_TESTS): $(wildcard language/*.kln)
lang: $(LANG_APPS) $(GIS)

lang-train: $(BUILD)/train_language
	@$(LANG_RUN) tools/language.py train

lang-evaluate: lang
	@$(LANG_RUN) tools/evaluate_language.py

lang-demo: lang
	@$(LANG_RUN) tools/ask.py 'Koliko korisnika gubi servis prekidom kabla T1?'
	@$(LANG_RUN) tools/ask.py 'Колико је слободних влакана на B1b?'
	@$(LANG_RUN) tools/ask.py 'Find an alternative fiber route between CA and CB'
	@$(LANG_RUN) tools/ask.py 'Izračunaj optical budget za ovu GPON trasu PON-1'

ask-v5: lang
	@$(LANG_RUN) tools/ask.py

lang-test: lang $(LANG_TESTS)
	@$(BUILD)/tests/language
	@$(BUILD)/debug/tests/language
	@$(LANG_RUN) tests/lang.py

lang-benchmark: lang
	@$(LANG_RUN) tests/lang_benchmark.py

.PHONY: dialog dialog-data dialog-train dialog-learn dialog-evaluate dialog-demo dialog-test dialog-benchmark ask-v5 ask-candidate
$(BUILD)/train_dialog $(BUILD)/debug/train_dialog: $(wildcard language/*.kln)
dialog: $(BUILD)/train_dialog $(BUILD)/language_cli $(GIS)

ask-v6: dialog
	@$(LANG_RUN) tools/dialog.py

ask-v6-candidate: dialog
	@$(LANG_RUN) tools/dialog.py --candidate

dialog-demo: dialog
	@printf '%s\n' 'Prati vlakno 501 iz CA preko T1a' 'А влакно 49?' 'Koliko je slobodnih vlakana na B1b?' 'A na E4b?' 'What is the optical budget for PON-1?' 'What about PON-2?' | $(LANG_RUN) tools/dialog.py

dialog-data:
	@$(LANG_RUN) tools/dialog_data.py --export "$(BUILD)/dialog-train.tsv"

dialog-train: $(BUILD)/train_dialog
	@$(LANG_RUN) tools/dialog_data.py

dialog-learn: $(BUILD)/train_dialog
	@$(LANG_RUN) tools/reviews.py

dialog-evaluate: dialog
	@$(LANG_RUN) tools/evaluate_dialog.py

dialog-test: dialog $(BUILD)/debug/train_dialog $(BUILD)/debug/language_cli
	@$(LANG_RUN) tests/dialog_test.py

dialog-benchmark: dialog
	@$(LANG_RUN) tests/lang_benchmark.py --dialog

SOURCE ?= examples/resilience
.PHONY: ask-v6 ask-v6-candidate english english-data english-train english-learn english-evaluate english-demo english-test english-benchmark network-learn
$(BUILD)/train_reply $(BUILD)/debug/train_reply: $(wildcard language/*.kln)
english: dialog $(BUILD)/train_reply

ask-v7: english graph
	@$(LANG_RUN) tools/assistant.py --model v7 --source "$(SOURCE)"

ask-v7-candidate: english graph
	@$(LANG_RUN) tools/assistant.py --model v7 --source "$(SOURCE)" --candidate

english-demo: english
	@printf '%s\n' 'How many free fibres are on B1b?' 'What about E4b?' 'Trace fiber 501 from CA through T1a' 'And fibre 49?' 'Who loses service if cable T1 breaks?' 'Колико је слободних влакана на B1b?' | $(LANG_RUN) tools/assistant.py --model v7

english-data:
	@$(LANG_RUN) tools/english_data.py --export "$(BUILD)/english-train.tsv"

english-train: $(BUILD)/train_dialog $(BUILD)/train_reply
	@$(LANG_RUN) tools/english_data.py
	@$(BUILD)/train_reply

english-learn: $(BUILD)/train_dialog
	@$(LANG_RUN) tools/english_data.py --learn

network-learn: $(GIS)
	@$(LANG_RUN) tools/closure_graph.py "$(SOURCE)"

english-evaluate: english
	@$(LANG_RUN) tools/evaluate_dialog.py --english

english-test: english $(BUILD)/debug/train_reply $(BUILD)/debug/language_cli
	@$(LANG_RUN) tests/english_test.py

english-benchmark: english
	@$(LANG_RUN) tests/lang_benchmark.py --english

.PHONY: ask-v7 ask-v7-candidate context context-demo context-data context-train context-learn context-evaluate context-test context-benchmark context-reproduce ndff-test
$(BUILD)/train_context $(BUILD)/tests/context $(BUILD)/debug/tests/context: $(wildcard language/*.kln)
context: english $(BUILD)/train_context

ask: recovery
	@$(LANG_RUN) tools/assistant.py --source "$(SOURCE)"

ask-candidate: recovery
	@$(LANG_RUN) tools/assistant.py --source "$(SOURCE)" --candidate

context-demo: context
	@printf '%s\n' 'Please tell me how many fibers are still free on section B1b according to our current records' 'What about E4b?' 'Can you tell me how many customers will lose service if the main cable T1 breaks?' 'Koji kablovi ulaze u spojnicu J1?' | $(LANG_RUN) tools/assistant.py

context-data:
	@$(LANG_RUN) tools/context_data.py --export "$(BUILD)/context-train.tsv"

context-train: $(BUILD)/train_context
	@$(LANG_RUN) tools/context_data.py

context-learn: $(BUILD)/train_context
	@$(LANG_RUN) tools/context_data.py --learn

context-evaluate: context
	@$(LANG_RUN) tools/evaluate_context.py

ndff-test: context
	@$(LANG_RUN) tools/reference.py examples/ndff

context-test: context $(BUILD)/tests/context $(BUILD)/debug/tests/context $(BUILD)/debug/language_cli ndff-test
	@$(BUILD)/tests/context
	@$(BUILD)/debug/tests/context
	@$(LANG_RUN) tests/context_test.py

context-benchmark: context
	@$(LANG_RUN) tests/lang_benchmark.py --context

context-reproduce: $(BUILD)/train_context
	@$(LANG_RUN) tests/lang_benchmark.py --reproduce

.PHONY: graph graph-train graph-learn graph-evaluate graph-demo graph-test graph-benchmark ask-graph-candidate
$(BUILD)/graph_splices $(BUILD)/debug/graph_splices $(BUILD)/tests/graph $(BUILD)/debug/tests/graph: $(wildcard gis/*.kln)
graph: $(BUILD)/graph_splices $(GIS)

graph-train: graph
	@$(LANG_RUN) tools/splice_graph.py train

graph-learn: graph
	@$(LANG_RUN) tools/splice_graph.py learn "$(SOURCE)"

ask-graph-candidate: recovery
	@$(LANG_RUN) tools/assistant.py --source "$(SOURCE)" --graph-candidate

graph-evaluate: graph
	@$(LANG_RUN) tools/evaluate_graph.py "$(SOURCE)"

graph-demo: graph context
	@printf '%s\n' 'Which cables enter closure J20?' '/splices J20' '/splices J20 K1b 500' 'Trace fiber 500 from CA through K1a' | $(LANG_RUN) tools/assistant.py --source examples/trunks

graph-test: graph context $(BUILD)/debug/graph_splices $(BUILD)/tests/graph $(BUILD)/debug/tests/graph
	@$(BUILD)/tests/graph
	@$(BUILD)/debug/tests/graph
	@$(LANG_RUN) tests/graph_test.py

graph-benchmark: graph
	@$(LANG_RUN) tests/graph_benchmark.py

.PHONY: workflow workflow-demo workflow-data workflow-train workflow-evaluate workflow-test workflow-benchmark
$(BUILD)/workflow $(BUILD)/debug/workflow: $(wildcard language/*.kln)
workflow: context graph $(BUILD)/workflow

workflow-demo: workflow
	@$(LANG_RUN) tools/assistant.py 'If cable T1 breaks, which services are affected and which independent backup paths are available?'
	@$(LANG_RUN) tools/assistant.py --source examples/trunks 'Analyze all transport cables between central offices CA and CD, identify suspicious splices and suggest alternative fiber routes.'
	@$(LANG_RUN) tools/assistant.py --source examples/trunks 'Which fiber should K1b 500 connect to at J20?'

workflow-data:
	@$(LANG_RUN) tools/workflow_data.py --export "$(BUILD)/workflow-train.tsv"

workflow-train: $(BUILD)/workflow
	@$(LANG_RUN) tools/workflow_data.py

workflow-evaluate: workflow
	@$(LANG_RUN) tools/evaluate_workflows.py

workflow-test: workflow $(BUILD)/debug/workflow $(BUILD)/debug/graph_splices
	@$(LANG_RUN) tests/workflow_test.py

workflow-benchmark: workflow
	@$(LANG_RUN) tests/workflow_benchmark.py

.PHONY: plans plans-demo plans-data plans-train plans-evaluate plans-test plans-benchmark plans-report
plans: workflow

plans-demo: plans
	@$(LANG_RUN) tools/assistant.py --source examples/trunk-plans '/compare K1 vs TR20 vs K1+R1'
	@$(LANG_RUN) tools/assistant.py 'Compare outages on cable T1 and trench TR01.'
	@$(LANG_RUN) tools/assistant.py 'What happens if T1 and B1 fail together?'
	@$(LANG_RUN) tools/assistant.py 'Compare recovery for T1 with and without separate trenches.'
	@$(LANG_RUN) tools/assistant.py 'Why was section E1a rejected as a backup for TRUNK-A?'
	@$(LANG_RUN) tools/assistant.py '/run How many free fibers are on B1b? | What is the optical budget for TRUNK-A?'

plans-data:
	@$(LANG_RUN) tools/plan_data.py --export "$(BUILD)/plans-train.tsv"

plans-train: $(BUILD)/workflow
	@$(LANG_RUN) tools/plan_data.py

plans-evaluate: plans
	@$(LANG_RUN) tools/evaluate_workflows.py --plans

plans-test: plans $(BUILD)/debug/workflow $(BUILD)/debug/transport
	@$(LANG_RUN) tests/plan_test.py

plans-benchmark: plans
	@$(LANG_RUN) tests/workflow_benchmark.py --plans

plans-report: plans
	@$(LANG_RUN) tools/plan_report.py > "$(BUILD)/trunk-plans.html"
	@echo "$(BUILD)/trunk-plans.html"

.PHONY: recovery recovery-demo recovery-test recovery-train recovery-data recovery-evaluate recovery-benchmark recovery-report
$(BUILD)/optimize $(BUILD)/debug/optimize: gis/wire.kln
recovery: plans $(BUILD)/optimize

recovery-demo: recovery
	@$(LANG_RUN) tools/assistant.py --source examples/allocation 'Optimize recovery for trench TR01.'
	@$(LANG_RUN) tools/assistant.py --source examples/allocation '/optimize TR01 --separate-trenches'

recovery-data:
	@$(LANG_RUN) tools/recovery_data.py --export "$(BUILD)/recovery-train.tsv"

recovery-train: $(BUILD)/workflow
	@$(LANG_RUN) tools/recovery_data.py

recovery-evaluate: recovery
	@$(LANG_RUN) tools/evaluate_workflows.py --recovery

recovery-test: recovery $(BUILD)/debug/optimize $(BUILD)/debug/workflow $(BUILD)/debug/transport
	@$(LANG_RUN) tests/recovery_test.py

recovery-benchmark: recovery
	@$(LANG_RUN) tests/recovery_benchmark.py

recovery-report: recovery
	@$(LANG_RUN) tools/allocation_report.py > "$(BUILD)/allocation.html"
	@echo "$(BUILD)/allocation.html"

.PHONY: community-check community-train
community-check:
	@$(LANG_RUN) tools/community.py
	@$(LANG_RUN) tests/community_test.py

community-train: recovery
	@$(LANG_RUN) tools/community.py --train
