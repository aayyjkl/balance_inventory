'use strict';

document.addEventListener('DOMContentLoaded', function () {
    const adminForms = document.querySelectorAll('#content-main form');
    if (adminForms.length === 0) return;

    function clearErrorInContainer(container) {
        if (!container) return;
        container.classList.remove('errors');
        container.querySelectorAll('ul.errorlist').forEach(list => list.remove());
    }

    function updateFormErrorBanner(form) {
        if (!form) return;
        const remainingErrors = form.querySelectorAll('ul.errorlist li').length;
        if (remainingErrors === 0) {
            form.querySelectorAll('.errornote').forEach(note => {
                note.hidden = true;
            });
        }
    }

    function isFieldFilled(el, fieldContainer) {
        const tag = el.tagName;
        const type = (el.type || '').toLowerCase();

        if (type === 'file') {
            return Boolean(el.files && el.files.length > 0);
        }
        if (type === 'checkbox') {
            if (fieldContainer && fieldContainer.querySelectorAll('input[type="checkbox"]').length > 1) {
                return fieldContainer.querySelectorAll('input[type="checkbox"]:checked').length > 0;
            }
            return el.checked;
        }
        if (type === 'radio') {
            if (!el.name) return el.checked;
            const form = el.form;
            if (!form) return el.checked;
            return Array.from(form.elements).some(
                item => item.name === el.name && item.checked
            );
        }
        if (tag === 'SELECT' || tag === 'INPUT' || tag === 'TEXTAREA') {
            return String(el.value || '').trim().length > 0;
        }
        return false;
    }

    function handleFieldInteraction(event) {
        const el = event.target;
        if (!el || !el.form) return;

        const form = el.form;
        const type = (el.type || '').toLowerCase();

        // 若取消勾選「包含財產標籤」，一併清除該筆財產清冊內所有連動必填紅字與紅框
        if (type === 'checkbox' && typeof el.name === 'string' && el.name.endsWith('-has_property_tag') && !el.checked) {
            const inlineBlock = el.closest('.inline-related');
            if (inlineBlock) {
                inlineBlock.querySelectorAll('.errors').forEach(node => node.classList.remove('errors'));
                inlineBlock.querySelectorAll('ul.errorlist').forEach(list => list.remove());
                updateFormErrorBanner(form);
                return;
            }
        }

        const td = el.closest('td');
        if (td) {
            if (isFieldFilled(el, td)) {
                clearErrorInContainer(td);
                updateFormErrorBanner(form);
            }
            return;
        }

        const fieldContainer =
            el.closest('.fieldBox') ||
            el.closest('.flex-container:not(.form-multiline)') ||
            el.closest('.form-row');
        if (!fieldContainer) return;

        if (isFieldFilled(el, fieldContainer)) {
            clearErrorInContainer(fieldContainer);
            const row = fieldContainer.closest('.form-row');
            if (row && !row.querySelector('.errors, ul.errorlist')) {
                row.classList.remove('errors');
            }
            updateFormErrorBanner(form);
        }
    }

    adminForms.forEach(form => {
        form.addEventListener('input', handleFieldInteraction);
        form.addEventListener('change', handleFieldInteraction);
    });
});
