function showPage(page) {
  document.querySelectorAll(".page").forEach(function (section) {
    section.classList.remove("active");
  });

  document.querySelectorAll(".nav-btn").forEach(function (button) {
    button.classList.remove("active");
  });

  document.getElementById("page-" + page).classList.add("active");
  document.querySelector('[data-page="' + page + '"]').classList.add("active");

  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.querySelectorAll(".chip").forEach(function (chip) {
  chip.addEventListener("click", function () {
    document.querySelectorAll(".chip").forEach(function (item) {
      item.classList.remove("active");
    });
    chip.classList.add("active");
  });
});

const searchInput = document.querySelector(".search");

if (searchInput) {
  searchInput.addEventListener("input", function () {
    const text = searchInput.value.toLowerCase();

    document.querySelectorAll(".card").forEach(function (card) {
      const name = card.textContent.toLowerCase();
      card.style.display = name.includes(text) ? "block" : "none";
    });
  });
}
