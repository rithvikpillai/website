function toggleProject(header) {
  const content = header.nextElementSibling;
  const toggleIcon = header.querySelector(".project-toggle");

  content.classList.toggle("open");

  // Always show "+"
  toggleIcon.textContent = "+";
}
