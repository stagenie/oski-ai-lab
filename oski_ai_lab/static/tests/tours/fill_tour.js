import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ailab_fill_tour", {
    steps: () => [
        { trigger: "button[name='ailab_fill_summary']", run: "click" },
        // La fiche ne devient « modifiée » qu'au retour de la proposition : c'est le signal attendu.
        { trigger: ".o_form_status_indicator_buttons:not(.invisible) .o_form_button_save" },
        {
            trigger: ".o_field_widget[name='summary'] input",
            run() {
                if (!this.anchor.value.startsWith("Réponse simulée")) {
                    throw new Error("Le résumé proposé n'est pas arrivé dans le champ.");
                }
            },
        },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_status_indicator_buttons.invisible:not(:visible)" },
    ],
});
