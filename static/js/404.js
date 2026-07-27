document.addEventListener('DOMContentLoaded', function () {
    document.body.classList.add('error-page-ready');

    const shell = document.querySelector('.error-page-shell');
    const link = document.querySelector('.default-img-link');

    if (shell) {
        shell.addEventListener('mouseenter', function () {
            shell.classList.add('is-hovered');
        });

        shell.addEventListener('mouseleave', function () {
            shell.classList.remove('is-hovered');
        });
    }

    if (link) {
        link.setAttribute('aria-label', '404 error illustration');
    }
});
