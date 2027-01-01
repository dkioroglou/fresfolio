const { defineComponent } = Vue;

import SectionCard from '/static/js/vue_assets/components/section_card.js'
import ChatSettings from '/static/js/vue_assets/components/chat_settings.js'

const ChatDrawer = defineComponent({
    name: 'ChatDrawer',
    components: {
        SectionCard,
        ChatSettings
    },
    props: {
        modelValue: { type: Boolean, default: false },
        width: { type: Number, default: 300 },
        projectId: { type: [String, Number], default: "" },
        expandAll: { type: Boolean, default: false },
        aiApiKeyFound: { type: Boolean, default: false }
    },
    emits: [
        'update:modelValue',
        'models-loaded',
        'delete-section',
        'pin-section',
        'get-view',
        'open-with-ace-editor',
        'start-process'
    ],
    data () {
        return {
            chatSections: [],
            fetchingChatSectionsToRender: false,
            chatPrompt: "",
            isSubmittingPrompt: false,
            oneShotPrompts: true,
            abortController: null,
            ai_models: [],
            allAiModels: [],
            selectedModel: "",
            showSelectAiModelDialog: false,
            showRearrangeChatSectionsDialog: false,
            chatSectionsOrder: "",
            isSavingChatSectionsOrder: false,
            showChatSettings: false,
            modelsDialogTab: "my-models",
            libraryQuery: "",
            libraryResults: [],
            libraryTotal: 0,
            librarySearched: false,
            isSearchingLibrary: false,
            isAddingModels: false,
            costRows: [],
            isFetchingCosts: false,
            isUpdatingCosts: false,
            isDeletingModel: false
        }
    },
    watch: {
        modelValue(isOpen) {
            if (!isOpen) {
                return;
            }
            if (this.chatSections.length === 0) {
                this.getChatSections();
            }
            this.$nextTick(() => {
                this.$refs.chatInput?.focus();
            });
        },
        modelsDialogTab(tab) {
            if (tab === 'costs' && !this.costRows.length && !this.isFetchingCosts) {
                this.fetchCostUpdates(false);
            }
        },
        aiApiKeyFound: {
            immediate: true,
            handler(found) {
                if (found) {
                    this.get_ai_models();
                }
            }
        }
    },
    computed: {
        selectedLibraryModels() {
            return this.libraryResults.filter(r => r.selected && !r.already_added);
        },
        canAddLibraryModels() {
            return this.selectedLibraryModels.length > 0 && this.selectedLibraryModels.every(
                r => (r.draftProvider || "").trim() && (r.draftName || "").trim()
            );
        },
        selectedCostRows() {
            return this.costRows.filter(r => r.selected);
        },
        canUpdateCosts() {
            return this.selectedCostRows.length > 0 && this.selectedCostRows.every(
                r => String(r.newInput ?? "").trim() && String(r.newOutput ?? "").trim()
            );
        }
    },
    beforeUnmount() {
        if (this.abortController) {
            this.abortController.abort();
        }
    },
    methods: {
        close() {
            this.$emit('update:modelValue', false);
        },
        notifyError(message) {
            this.$q.notify({
                message: message,
                color: 'negative',
                position: "top-right"
            })
        },
        removeSection(sectionID) {
            this.chatSections = this.chatSections.filter(section => section.ID !== sectionID);
        },
        insertInstructionInPrompt(name) {
            const line = "@instructions: " + name;
            const prompt = this.chatPrompt || "";
            const alreadyAdded = prompt.split("\n").some(l => l.trim() === line);
            if (!alreadyAdded) {
                const separator = prompt && !prompt.endsWith("\n") ? "\n" : "";
                this.chatPrompt = prompt + separator + line + "\n";
            }
            this.$nextTick(() => {
                this.$refs.chatInput?.focus();
            });
        },
        chatSectionsToOrderText() {
            // Same "ID-title" format used by the "Rearrange sections" dialog of chapters.
            return this.chatSections.map(section => section['ID'] + "-" + section['title'] + "\n").join("");
        },
        async copyChatSectionsIDs() {
            const text = this.chatSectionsToOrderText();
            try {
                if (window.Quasar && typeof Quasar.copyToClipboard === 'function') {
                    await Quasar.copyToClipboard(text);
                } else {
                    await navigator.clipboard.writeText(text);
                }
                this.$q.notify({
                    message: "Copied " + this.chatSections.length + " section IDs",
                    color: 'green',
                    position: "top-right"
                })
            } catch (error) {
                console.error(error);
                this.notifyError("Failed to copy section IDs");
            }
        },
        rearrangeChatSections() {
            this.chatSectionsOrder = this.chatSectionsToOrderText();
            this.showRearrangeChatSectionsDialog = true;
        },
        async setChatSectionsOrder() {
            this.isSavingChatSectionsOrder = true;
            try {
                const response = await fetch("/api/set-chat-sections-order", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        "projectID": this.projectId,
                        "sectionsOrder": this.chatSectionsOrder
                    })
                });

                if (response.ok) {
                    const data = await response.json();
                    this.showRearrangeChatSectionsDialog = false;
                    if (data['ignored'] && data['ignored'].length) {
                        this.$q.notify({
                            message: "Sections not found and ignored: " + data['ignored'].join(", "),
                            color: 'warning',
                            position: "top-right"
                        })
                    }
                    await this.getChatSections();
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Something went wrong");
            } finally {
                this.isSavingChatSectionsOrder = false;
            }
        },
        async getChatSections() {
            this.fetchingChatSectionsToRender = true;
            try {
                const response = await fetch("/api/get-chat-sections", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify(
                        {
                            "projectID": this.projectId
                        }
                    )
                });

                if (response.ok) {
                    this.chatSections = await response.json();
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
            } finally {
                this.fetchingChatSectionsToRender = false;
            }
        },
        handleChatKeydown(e) {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                if (this.chatPrompt.trim() && !this.isSubmittingPrompt) {
                    this.submitChatPrompt();
                }
            }
        },
        async submitChatPrompt() {
            this.isSubmittingPrompt = true;
            this.abortController = new AbortController();
            try {
                const response = await fetch("/api/submit-prompt-to-ai", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    signal: this.abortController.signal,
                    body: JSON.stringify({
                        "projectID": this.projectId,
                        "prompt": this.chatPrompt,
                        "model": this.selectedModel,
                        "oneShotPrompts": this.oneShotPrompts
                    })
                });

                if (response.ok) {
                    this.fetchingChatSectionsToRender = true;
                    const data = await response.json();
                    if (data['to_stdout']) {
                        this.$q.notify({
                            message: "Response written to stdout",
                            color: 'green',
                            position: "top-right"
                        })
                    } else if (this.oneShotPrompts) {
                        localStorage.setItem(data['sectionData']['ID'], 'true');
                        this.chatSections = [data['sectionData']];
                    } else {
                        localStorage.setItem(data['sectionData']['ID'], 'true');
                        this.chatSections.unshift(data['sectionData']);
                    }
                    this.chatPrompt = "";
                    this.fetchingChatSectionsToRender = false;
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                if (error.name === 'AbortError') {
                    this.$q.notify({
                        message: 'Prompt cancelled',
                        color: 'warning',
                        position: "top-right"
                    })
                } else {
                    console.error(error);
                }
            } finally {
                this.isSubmittingPrompt = false;
                this.fetchingChatSectionsToRender = false;
                this.abortController = null;
                this.$nextTick(() => {
                    this.$refs.chatInput?.focus();
                });
            }
        },
        stopChatPrompt() {
            if (this.abortController) {
                this.abortController.abort();
            }
            fetch('/api/cancel-prompt-to-ai', { method: 'POST' }).catch(error => {
                console.error('Failed to send cancel request:', error);
            });
        },
        async clearChat() {
            try {
                const response = await fetch("/api/clear-ai-chat-sections", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify(
                        {
                            "projectID": this.projectId
                        }
                    )
                });

                if (response.ok) {
                    this.chatSections = []
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
            }
        },
        async get_ai_models() {
            try {
                const response = await fetch("/api/get-ai-models", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({})
                });

                if (response.ok) {
                    const data = await response.json();
                    this.applyAiModels(data['ai_models'] || []);
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
            }
        },
        getDefaultAiModel() {
            for (const vendor of this.ai_models) {
                for (const m of vendor.models) {
                    if (m.default === "yes") {
                        this.selectedModel = m.model
                        return
                    }
                }
            }
            this.selectedModel = null
        },
        selectAiModel(model) {
            this.selectedModel = model;
            this.showSelectAiModelDialog = false;
        },
        setAiModelDefault(vendorName, modelName) {
            this.selectedModel = modelName;
            this.ai_models.forEach(v => {
                v.models.forEach(m => {
                    m.default = 'no'
                })
            })
            const vendor = this.ai_models.find(v => v.vendor === vendorName)
            const model = vendor.models.find(m => m.model === modelName)
            model.default = 'yes'
            this.showSelectAiModelDialog = false;
            this.storeAiModels();
        },
        confirmDeleteAiModel(vendorName, model) {
            this.$q.dialog({
                title: "Delete model?",
                message: "'" + (model.name || model.model) + "' (" + model.model + ") will be removed from your models."
                    + (model.default === 'yes' ? " This is your default model, so you will need to set a new default." : ""),
                cancel: true,
                persistent: true
            }).onOk(() => {
                this.deleteAiModel(vendorName, model.model);
            });
        },
        async deleteAiModel(vendorName, modelID) {
            if (this.isDeletingModel) {
                return;
            }
            this.isDeletingModel = true;
            try {
                const response = await this.postJSON("/api/delete-ai-model", {
                    "vendor": vendorName,
                    "model": modelID
                });
                if (response.ok) {
                    const data = await response.json();
                    this.applyAiModels(data['ai_models']);
                    // Let the deleted model be added again from the current library results.
                    const owned = new Set(this.allAiModels.map(m => String(m.model).toLowerCase()));
                    this.libraryResults.forEach(r => {
                        r.already_added = owned.has(r.model.toLowerCase());
                    });
                    this.costRows = [];
                    this.$q.notify({
                        message: "Model deleted",
                        color: 'green',
                        position: "top-right"
                    })
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Something went wrong");
            } finally {
                this.isDeletingModel = false;
            }
        },
        async storeAiModels() {
            try {
                const response = await fetch("/api/store-ai-models", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({"ai_models":this.ai_models})
                });

                if (!response.ok) {
                    this.notifyError("Error storing AI models");
                }
            } catch (error) {
                console.error(error);
            }
        },
        applyAiModels(aiModels) {
            this.ai_models = Array.isArray(aiModels) ? aiModels : [];
            this.allAiModels = this.ai_models.flatMap(v => (v.models || []).map(m => ({ ...m, vendor: v.vendor })));
            if (!this.selectedModel || !this.allAiModels.some(m => m.model === this.selectedModel)) {
                this.getDefaultAiModel();
            }
            this.$emit('models-loaded', this.ai_models.length);
        },
        postJSON(url, payload) {
            return fetch(url, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload)
            });
        },
        suggestProvider(modelID) {
            return modelID.includes("/") ? modelID.split("/")[0] : "";
        },
        suggestModelName(modelID) {
            return modelID.split("/").pop();
        },
        async searchLibraryModels(refresh = false) {
            if (this.isSearchingLibrary) {
                return;
            }
            this.isSearchingLibrary = true;
            try {
                const response = await this.postJSON("/api/search-library-models", {
                    "query": this.libraryQuery || "",
                    "refresh": refresh
                });
                if (response.ok) {
                    const data = await response.json();
                    this.libraryResults = (data['models'] || []).map(m => ({
                        ...m,
                        selected: false,
                        draftProvider: m.provider || "",
                        draftName: "",
                        draftInput: m.input || "",
                        draftOutput: m.output || ""
                    }));
                    this.libraryTotal = data['total'] || 0;
                    this.librarySearched = true;
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Cannot reach the model library");
            } finally {
                this.isSearchingLibrary = false;
            }
        },
        async addSelectedLibraryModels() {
            const selected = this.selectedLibraryModels;
            if (!this.canAddLibraryModels) {
                return;
            }
            this.isAddingModels = true;
            try {
                const response = await this.postJSON("/api/add-ai-models", {
                    "models": selected.map(r => ({
                        "model": r.model,
                        "provider": (r.draftProvider || "").trim(),
                        "name": (r.draftName || "").trim(),
                        "input": String(r.draftInput ?? "").trim(),
                        "output": String(r.draftOutput ?? "").trim()
                    }))
                });
                if (response.ok) {
                    const data = await response.json();
                    this.applyAiModels(data['ai_models']);
                    selected.forEach(r => {
                        r.already_added = true;
                        r.selected = false;
                    });
                    this.costRows = [];
                    this.$q.notify({
                        message: "Added " + selected.length + " model(s)",
                        color: 'green',
                        position: "top-right"
                    })
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Something went wrong");
            } finally {
                this.isAddingModels = false;
            }
        },
        async fetchCostUpdates(refresh = false) {
            this.isFetchingCosts = true;
            try {
                const response = await this.postJSON("/api/get-ai-models-cost-updates", {"refresh": refresh});
                if (response.ok) {
                    const data = await response.json();
                    this.costRows = (data['models'] || []).map(r => ({
                        ...r,
                        selected: !!(r.found && r.changed),
                        newInput: r.found && r.library_input ? r.library_input : r.input,
                        newOutput: r.found && r.library_output ? r.library_output : r.output
                    }));
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Cannot reach the model library");
            } finally {
                this.isFetchingCosts = false;
            }
        },
        selectChangedCostRows() {
            this.costRows.forEach(r => {
                r.selected = !!(r.found && r.changed);
            });
        },
        async updateSelectedCosts() {
            if (!this.canUpdateCosts) {
                return;
            }
            this.isUpdatingCosts = true;
            try {
                const costs = this.selectedCostRows.map(r => ({
                    "model": r.model,
                    "input": String(r.newInput ?? "").trim(),
                    "output": String(r.newOutput ?? "").trim()
                }));
                const response = await this.postJSON("/api/update-ai-models-costs", {"costs": costs});
                if (response.ok) {
                    const data = await response.json();
                    this.applyAiModels(data['ai_models']);
                    this.$q.notify({
                        message: "Updated costs of " + costs.length + " model(s)",
                        color: 'green',
                        position: "top-right"
                    })
                    await this.fetchCostUpdates(false);
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Something went wrong");
            } finally {
                this.isUpdatingCosts = false;
            }
        }
    },
    template: `
    <q-drawer 
        overlay
        :model-value="modelValue"
        @update:model-value="$emit('update:modelValue', $event)"
        side='right' 
        class="app-page-container-color" 
        :width="width"
    >
        <div class="col q-px-xl">

            <div class="q-mt-md q-mb-md row items-center justify-between">
                <div class="column">
                    <div class="row items-center">
                        <q-btn 
                            round
                            color="primary" 
                            size='sm' 
                            @click="close" 
                            icon="close"
                        />
                        <h3 class="q-ml-md q-ma-none">AI chat with:</h3> &nbsp; {{selectedModel}}
                    </div>

                    <div class="row items-center" style="padding-left:45px;">
                        <q-checkbox
                            v-model="oneShotPrompts"
                            size="sm"
                            dense
                            :dark="$q.dark.isActive"
                            label="One-shot prompts"
                            color="primary"
                            keep-color
                        >
                            <q-tooltip class="bg-primary" :offset="[10, 10]">
                                Uncheck to send whole conversations to AI.
                            </q-tooltip>
                        </q-checkbox>
                    </div>
                </div>

                <div class="row">
                    <q-btn
                        v-if="chatSections.length"
                        round
                        class="q-mr-md"
                        icon="content_copy"
                        color="primary"
                        @click="copyChatSectionsIDs"
                    >
                        <q-tooltip class="bg-primary" :offset="[10, 10]">
                            Copy section IDs
                        </q-tooltip>
                    </q-btn>
                    <q-btn
                        round
                        class="q-mr-md"
                        icon="low_priority"
                        color="primary"
                        :disable="isSubmittingPrompt"
                        @click="rearrangeChatSections"
                    >
                        <q-tooltip class="bg-primary" :offset="[10, 10]">
                            Rearrange sections
                        </q-tooltip>
                    </q-btn>
                    <q-btn
                        v-if="chatSections.length"
                        round
                        class="q-mr-md"
                        icon="cleaning_services"
                        color="primary"
                        @click="clearChat"
                    >
                        <q-tooltip class="bg-primary" :offset="[10, 10]">
                            Clear chat
                        </q-tooltip>
                    </q-btn>
                    <q-btn
                        round
                        class="q-mr-md"
                        icon="refresh"
                        color="primary"
                        @click="getChatSections"
                    >
                        <q-tooltip class="bg-primary" :offset="[10, 10]">
                            Refresh chat
                        </q-tooltip>
                    </q-btn>

                    <q-btn
                        round
                        class="q-mr-md"
                        icon="tune"
                        color="primary"
                        @click="showChatSettings = true"
                    >
                        <q-tooltip class="bg-primary" :offset="[10, 10]">
                            AI instructions
                        </q-tooltip>
                    </q-btn>

                    <q-btn
                        class="q-mr-md"
                        label="Manage models"
                        color="primary"
                        @click="showSelectAiModelDialog=true"
                    />
                </div>
            </div>

            <div class="row q-gutter-xs q-mb-sm">
                <q-btn
                    v-for="m in allAiModels"
                    :key="m.model"
                    dense
                    no-caps
                    size="sm"
                    class="q-px-sm"
                    :label="m.name"
                    :color="selectedModel === m.model ? 'primary' : 'grey-7'"
                    :outline="selectedModel !== m.model"
                    :disable="isSubmittingPrompt"
                    @click="selectedModel = m.model"
                >
                    <q-tooltip>
                        {{ m.vendor }} · in: {{ m.input }} · out: {{ m.output }}
                    </q-tooltip>
                </q-btn>
            </div>

            <div class="prompt-box q-pa-sm q-mb-md">
                <q-input
                    ref="chatInput"
                    v-model="chatPrompt"
                    type="textarea"
                    autogrow
                    dense
                    :dark="$q.dark.isActive"
                    borderless
                    placeholder="User prompt..."
                    class="prompt-input"
                    :input-style="{ maxHeight: '200px', overflowY: 'auto' }"
                    :disable="isSubmittingPrompt"
                    @keydown="handleChatKeydown"
                >
                    <template v-slot:after>
                        <q-btn
                            v-if="isSubmittingPrompt"
                            round
                            dense
                            flat
                            color="negative"
                            icon="stop"
                            @click="stopChatPrompt"
                        />
                        <q-btn
                            round
                            dense
                            flat
                            :disable="!chatPrompt.trim() || isSubmittingPrompt"
                            :loading="isSubmittingPrompt"
                            :color="chatPrompt.trim() ? 'primary' : 'grey-5'"
                            icon="send"
                            @click="submitChatPrompt"
                        >
                            <template v-slot:loading>
                                <q-spinner-dots color="primary" />
                            </template>
                        </q-btn>
                    </template>
                </q-input>
            </div>

            <Transition name="fade">
                <div v-if="fetchingChatSectionsToRender" key="loading" class="app-spinner-container q-mt-xl">
                    <q-spinner
                        color="primary"
                        size="2em"
                    />
                    <p class="app-main-text-color">Loading chat, please wait...</p>
                </div>

                <div v-else key="content">
                    <template v-if="chatSections.length">
                        <section-card 
                            v-for="(sectionJSON, index) in chatSections" :key="sectionJSON.projectID + '-' + sectionJSON.ID" 
                            :section-data="chatSections[index]" 
                            :expand-section="expandAll"
                            @delete-section="(...args) => $emit('delete-section', ...args)"
                            @pin-section="(...args) => $emit('pin-section', ...args)"
                            @get-view="(...args) => $emit('get-view', ...args)"
                            @open-with-ace-editor="(...args) => $emit('open-with-ace-editor', ...args)"
                            @start-process="(...args) => $emit('start-process', ...args)"
                        />
                    </template>
                    <div v-else>
                        <p class="app-main-text-color">Chat is empty</p>
                    </div>
                </div>
            </Transition>

            <!-- CHAT SETTINGS DIALOG START -->
            <chat-settings
                v-model="showChatSettings"
                @insert-instruction="insertInstructionInPrompt"
            />
            <!-- CHAT SETTINGS DIALOG END -->

            <!-- SELECT AI MODEL DIALOG START -->
            <q-dialog v-model="showSelectAiModelDialog">
                <q-card style="width: 1200px; max-width: 80vw;" class="model-select-card">
                    <q-card-section class="row items-center q-py-md bg-primary text-white">
                        <q-icon name="smart_toy" size="28px" class="q-mr-sm" />
                        <div class="text-h6">Manage AI Models</div>
                        <q-space />
                        <q-btn icon="close" flat round dense v-close-popup />
                    </q-card-section>

                    <q-tabs
                        v-model="modelsDialogTab"
                        dense
                        align="left"
                        class="text-primary"
                        active-color="primary"
                        indicator-color="primary"
                        narrow-indicator
                    >
                        <q-tab name="my-models" icon="list" label="My models" no-caps />
                        <q-tab name="library" icon="travel_explore" label="Model library" no-caps />
                        <q-tab name="costs" icon="price_change" label="Update costs" no-caps />
                    </q-tabs>

                    <q-separator />

                    <q-tab-panels v-model="modelsDialogTab" animated keep-alive>
                    <q-tab-panel name="my-models" class="q-pa-none">
                        <q-scroll-area style="height: 65vh;">
                            <q-list class="q-pa-md">
                                <div v-if="!ai_models.length" class="text-grey-7 q-pa-md">
                                    No models yet. Use the "Model library" tab to add models.
                                </div>
                                <q-expansion-item
                                    v-for="vendor in ai_models"
                                    :key="vendor.vendor"
                                    group="vendors"
                                    icon="dns"
                                    :label="vendor.vendor"
                                    header-class="text-weight-bold text-capitalize vendor-header"
                                    class="q-mb-sm vendor-group"
                                >
                                    <q-list separator class="q-pl-md q-pb-sm">
                                        <q-item
                                            v-for="m in vendor.models"
                                            :key="m.model"
                                            clickable
                                            v-ripple
                                            :active="selectedModel === m.model"
                                            active-class="bg-blue-grey-10 text-primary"
                                            class="model-item rounded-borders q-my-xs"
                                            @click="selectAiModel(m.model)"
                                        >
                                            <q-item-section avatar>
                                                <q-icon
                                                    :name="selectedModel === m.model ? 'radio_button_checked' : 'radio_button_unchecked'"
                                                    :color="selectedModel === m.model ? 'primary' : 'grey-8'"
                                                />
                                            </q-item-section>

                                            <q-item-section>
                                                <q-item-label class="text-weight-medium">{{ m.model }}</q-item-label>
                                                <q-item-label caption>
                                                    <q-badge outline color="green" class="q-mr-xs">
                                                        in {{ m.input }}
                                                    </q-badge>
                                                    <q-badge outline color="deep-orange">
                                                        out {{ m.output }}
                                                    </q-badge>
                                                </q-item-label>
                                            </q-item-section>

                                            <q-item-section side top>
                                                <div class="row items-center no-wrap q-gutter-xs">
                                                    <q-btn
                                                        flat
                                                        round
                                                        dense
                                                        :icon="m.default === 'yes' ? 'star' : 'star_border'"
                                                        :color="m.default === 'yes' ? 'amber' : 'grey-5'"
                                                        @click.stop="setAiModelDefault(vendor.vendor, m.model)"
                                                    >
                                                        <q-tooltip>
                                                            {{ m.default === 'yes' ? 'Default model' : 'Set as default' }}
                                                        </q-tooltip>
                                                    </q-btn>
                                                    <q-btn
                                                        flat
                                                        round
                                                        dense
                                                        icon="delete"
                                                        color="negative"
                                                        :disable="isDeletingModel"
                                                        @click.stop="confirmDeleteAiModel(vendor.vendor, m)"
                                                    >
                                                        <q-tooltip>Delete model</q-tooltip>
                                                    </q-btn>
                                                </div>
                                            </q-item-section>
                                        </q-item>
                                    </q-list>
                                </q-expansion-item>
                            </q-list>
                        </q-scroll-area>
                    </q-tab-panel>

                    <q-tab-panel name="library" class="q-pa-md">
                        <div class="row items-center q-gutter-sm q-mb-sm no-wrap">
                            <q-input
                                v-model="libraryQuery"
                                dense
                                outlined
                                clearable
                                class="col"
                                placeholder="Search the Requesty model library (e.g. claude sonnet)"
                                @keydown.enter.prevent="searchLibraryModels(false)"
                            >
                                <template v-slot:prepend>
                                    <q-icon name="search" />
                                </template>
                            </q-input>
                            <q-btn color="primary" label="Search" no-caps :loading="isSearchingLibrary" @click="searchLibraryModels(false)" />
                            <q-btn flat round color="primary" icon="refresh" :disable="isSearchingLibrary" @click="searchLibraryModels(true)">
                                <q-tooltip>Reload the model library from Requesty</q-tooltip>
                            </q-btn>
                        </div>
                        <div v-if="librarySearched" class="text-caption text-grey-7 q-mb-sm">
                            Showing {{ libraryResults.length }} of {{ libraryTotal }} matching models. Costs are per 1M tokens.
                            Provider and name are required for every selected model.
                        </div>
                        <q-scroll-area style="height: 48vh;">
                            <div v-if="librarySearched && !libraryResults.length" class="text-grey-7 q-pa-md">
                                No models matched the query.
                            </div>
                            <q-list separator>
                                <q-item v-for="r in libraryResults" :key="r.model" class="q-py-sm">
                                    <q-item-section side top>
                                        <q-checkbox v-model="r.selected" :disable="r.already_added" dense />
                                    </q-item-section>
                                    <q-item-section>
                                        <q-item-label class="text-weight-medium">
                                            {{ r.model }}
                                            <q-badge v-if="r.already_added" color="grey-7" class="q-ml-sm">already added</q-badge>
                                        </q-item-label>
                                        <q-item-label caption>
                                            <span v-if="r.provider">provider: {{ r.provider }} · </span>
                                            <q-badge outline color="green" class="q-mr-xs">in {{ r.input || 'NA' }}</q-badge>
                                            <q-badge outline color="deep-orange" class="q-mr-xs">out {{ r.output || 'NA' }}</q-badge>
                                            <span v-if="r.context_window">context {{ r.context_window }}</span>
                                        </q-item-label>
                                        <q-item-label v-if="r.description" caption lines="2">{{ r.description }}</q-item-label>
                                        <div v-if="r.selected" class="row q-col-gutter-sm q-mt-xs">
                                            <q-input
                                                class="col-3"
                                                v-model="r.draftProvider"
                                                dense
                                                outlined
                                                label="Provider *"
                                                :placeholder="suggestProvider(r.model)"
                                                :error="!(r.draftProvider || '').trim()"
                                                hide-bottom-space
                                            />
                                            <q-input
                                                class="col-4"
                                                v-model="r.draftName"
                                                dense
                                                outlined
                                                label="Name *"
                                                :placeholder="suggestModelName(r.model)"
                                                :error="!(r.draftName || '').trim()"
                                                hide-bottom-space
                                            />
                                            <q-input class="col-2" v-model="r.draftInput" dense outlined label="Input cost" hide-bottom-space />
                                            <q-input class="col-2" v-model="r.draftOutput" dense outlined label="Output cost" hide-bottom-space />
                                        </div>
                                    </q-item-section>
                                </q-item>
                            </q-list>
                        </q-scroll-area>
                        <div class="row items-center q-mt-md">
                            <div class="text-caption text-grey-7">{{ selectedLibraryModels.length }} selected</div>
                            <q-space />
                            <q-btn
                                color="primary"
                                no-caps
                                label="Add selected models"
                                :disable="!canAddLibraryModels"
                                :loading="isAddingModels"
                                @click="addSelectedLibraryModels"
                            />
                        </div>
                    </q-tab-panel>

                    <q-tab-panel name="costs" class="q-pa-md">
                        <div class="row items-center q-mb-sm">
                            <div class="text-caption text-grey-7">
                                Compare the costs of your models with the Requesty model library (costs per 1M tokens).
                            </div>
                            <q-space />
                            <q-btn flat no-caps color="primary" icon="refresh" label="Fetch latest costs" :loading="isFetchingCosts" @click="fetchCostUpdates(true)" />
                        </div>
                        <q-scroll-area style="height: 48vh;">
                            <div v-if="!costRows.length && !isFetchingCosts" class="text-grey-7 q-pa-md">
                                No models to compare.
                            </div>
                            <q-list separator>
                                <q-item v-for="r in costRows" :key="r.vendor + '-' + r.model" class="q-py-sm">
                                    <q-item-section side top>
                                        <q-checkbox v-model="r.selected" dense />
                                    </q-item-section>
                                    <q-item-section>
                                        <q-item-label class="text-weight-medium">
                                            {{ r.name || r.model }}
                                            <span class="text-caption text-grey-7">{{ r.vendor }} · {{ r.model }}</span>
                                            <q-badge v-if="!r.found" color="grey-7" class="q-ml-sm">not in library</q-badge>
                                            <q-badge v-else-if="r.changed" color="orange" class="q-ml-sm">cost changed</q-badge>
                                            <q-badge v-else outline color="green" class="q-ml-sm">up to date</q-badge>
                                        </q-item-label>
                                        <q-item-label caption>
                                            current: in {{ r.input || 'NA' }} · out {{ r.output || 'NA' }}
                                            <span v-if="r.found"> | library: in {{ r.library_input || 'NA' }} · out {{ r.library_output || 'NA' }}</span>
                                        </q-item-label>
                                        <div v-if="r.selected" class="row q-col-gutter-sm q-mt-xs">
                                            <q-input class="col-3" v-model="r.newInput" dense outlined label="New input cost" hide-bottom-space />
                                            <q-input class="col-3" v-model="r.newOutput" dense outlined label="New output cost" hide-bottom-space />
                                        </div>
                                    </q-item-section>
                                </q-item>
                            </q-list>
                        </q-scroll-area>
                        <div class="row items-center q-mt-md">
                            <q-btn flat no-caps color="primary" label="Select changed" :disable="!costRows.length" @click="selectChangedCostRows" />
                            <q-space />
                            <q-btn
                                color="primary"
                                no-caps
                                label="Update selected costs"
                                :disable="!canUpdateCosts"
                                :loading="isUpdatingCosts"
                                @click="updateSelectedCosts"
                            />
                        </div>
                    </q-tab-panel>
                    </q-tab-panels>

                    <q-separator />

                    <q-card-actions align="right" class="q-pa-md">
                        <div class="q-mr-auto text-caption text-grey-7" v-if="selectedModel && modelsDialogTab === 'my-models'">
                            Selected as default: <span class="text-weight-medium text-primary">{{ selectedModel }}</span>
                        </div>
                    </q-card-actions>
                </q-card>
            </q-dialog>
            <!-- SELECT AI MODEL DIALOG END -->

            <!-- REARRANGE CHAT SECTIONS DIALOG START -->
            <q-dialog v-model="showRearrangeChatSectionsDialog" persistent>
                <q-card class="app-bg-color-5" style="min-width: 700px; max-width: 90vw;">
                    <q-card-section>
                        <div class="text-h6">Edit Chat Sections</div>
                        <div class="text-caption">
                            One section per line as "ID-title" or "ID". The top line is the newest message.
                            Added sections get the "ai-chat" tag. Removed sections lose it.
                        </div>
                    </q-card-section>

                    <q-card-section>
                        <q-input
                            v-model="chatSectionsOrder"
                            type="textarea"
                            autogrow
                            outlined
                            autofocus
                        />
                    </q-card-section>

                    <q-card-actions align="right">
                        <q-btn flat color="secondary" label="Cancel" v-close-popup />
                        <q-btn
                            flat
                            color="secondary"
                            label="Save"
                            :loading="isSavingChatSectionsOrder"
                            @click="setChatSectionsOrder"
                        />
                    </q-card-actions>
                </q-card>
            </q-dialog>
            <!-- REARRANGE CHAT SECTIONS DIALOG END -->

        </div>
    </q-drawer>
    `
});

export default ChatDrawer;
