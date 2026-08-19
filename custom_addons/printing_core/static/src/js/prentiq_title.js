/** Prentiq product identity: brand the browser title.
 *  Extension-safe: uses the public title service zones only — the final
 *  title becomes "Prentiq - <current action>". */
import { registry } from "@web/core/registry";

export const prentiqTitleService = {
    dependencies: ["title"],
    start(env, { title }) {
        title.setParts({ prentiq: "Prentiq" });
    },
};

registry.category("services").add("prentiq_title", prentiqTitleService);
