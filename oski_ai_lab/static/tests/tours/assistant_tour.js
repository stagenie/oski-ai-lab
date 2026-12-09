import { registry } from "@web/core/registry";

/** L'identifiant de la demande ouverte, lu dans l'adresse : /odoo/ai-lab/<id>. */
const requestId = () => Number(window.location.pathname.split("/").pop());

registry.category("web_tour.tours").add("ailab_assistant_tour", {
    steps: () => [
        { trigger: ".o_form_view .o_field_widget[name='name']" },
        { trigger: ".o_ailab_assistant_toggle", run: "click" },
        {
            trigger: "textarea[name='ailab_question']",
            run: `edit outil:count_records {"model": "ailab.request"}`,
        },
        { trigger: "button[name='ailab_send']", run: "click" },
        { trigger: ".o_ailab_turn[data-role='assistant']:contains(Résultat)" },
        {
            trigger: "textarea[name='ailab_question']",
            async run(actions) {
                await actions.edit(
                    `outil:update_record {"model": "ailab.request", "id": ${requestId()}, "values": {"state": "done"}}`
                );
            },
        },
        { trigger: "button[name='ailab_send']", run: "click" },
        { trigger: ".o_ailab_proposal[data-status='pending']:contains(Traitée)" },
        { trigger: "button[name='ailab_confirm']", run: "click" },
        { trigger: ".o_ailab_proposal[data-status='done']" },
        // Effacer vide la conversation sans refermer le panneau.
        { trigger: "button[name='ailab_clear']", run: "click" },
        { trigger: ".o_ailab_turns:not(:has(.o_ailab_turn))" },
        { trigger: "textarea[name='ailab_question']" },
    ],
});
