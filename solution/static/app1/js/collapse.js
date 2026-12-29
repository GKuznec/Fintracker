document.querySelectorAll("[data-collapse]").forEach((box) => {
    const limit = Number(box.dataset.collapse);
    const rows = box.querySelectorAll("tbody tr");
    const button = box.querySelector("[data-collapse-toggle]");

    if (rows.length <= limit) {
        return;
    }

    let expanded = false;

    const render = () => {
        rows.forEach((row, index) => {
            row.hidden = !expanded && index >= limit;
        });
        button.textContent = expanded ? "Show less" : `Show more (${rows.length - limit})`;
    };

    button.hidden = false;
    button.addEventListener("click", () => {
        expanded = !expanded;
        render();
    });
    render();
});