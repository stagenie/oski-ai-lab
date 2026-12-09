import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ailab_draft_tour", {
    steps: () => [
        { trigger: "button.o-mail-Chatter-sendMessage", run: "click" },
        { trigger: ".o-mail-Composer button[name='ailab-draft']", run: "click" },
        { trigger: ".modal textarea[name='ailab_instruction']", run: "edit Remercier pour la visite" },
        { trigger: ".modal button[name='ailab_propose']", run: "click" },
        {
            trigger: ".modal textarea[name='ailab_text']",
            run() {
                if (!this.anchor.value.startsWith("Réponse simulée")) {
                    throw new Error("La proposition n'est pas arrivée dans le dialogue.");
                }
            },
        },
        { trigger: ".modal button[name='ailab_insert']", run: "click" },
        {
            trigger: ".o-mail-Composer-input",
            run() {
                if (!this.anchor.value.includes("Remercier pour la visite")) {
                    throw new Error("La proposition n'est pas arrivée dans le compositeur.");
                }
            },
        },
    ],
});
