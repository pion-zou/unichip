(function () {
    'use strict';

    var $ = function (selector, root) { return (root || document).querySelector(selector); };
    var $$ = function (selector, root) { return Array.prototype.slice.call((root || document).querySelectorAll(selector)); };

    function closestButton(text) {
        return $$('button').filter(function (button) {
            return button.textContent.trim() === text;
        });
    }

    function goToRfq() {
        var form = document.getElementById('quick-rfq');
        if (!form) {
            window.location.href = '/#quick-rfq';
            return;
        }
        form.scrollIntoView({ behavior: 'smooth', block: 'center' });
        var input = form.querySelector('input[placeholder^="e.g. STM32"]');
        if (input) {
            window.setTimeout(function () { input.focus({ preventScroll: true }); }, 420);
        }
    }

    /* ---------------------------------------------------------------------
       Desktop navigation dropdowns
       --------------------------------------------------------------------- */
    var navigation = {
        Sourcing: [
            ['Manufacturers', '/manufacturers'],
            ['Categories', '/categories'],
            ['Obsolete & allocated', '/categories#eol'],
            ['Quality grades', '/categories#auto']
        ],
        Services: [
            ['Verification process', '/verification'],
            ['Lab equipment', '/verification#tests'],
            ['Certificate of conformance', '/verification#coc'],
            ['Logistics & fulfillment', '/logistics'],
            ['Export compliance', '/export-compliance']
        ],
        Industries: [
            ['All industries', '/industries'],
            ['Automotive', '/industries#automotive'],
            ['Aerospace (non-ITAR)', '/industries#aerospace-and-defense'],
            ['Industrial', '/industries#industrial'],
            ['Medical', '/industries#medical'],
            ['Telecom / Networking', '/industries#telecom-networking']
        ],
        About: [
            ['About', '/about'],
            ['Why independent', '/why-us'],
            ['Quality approach', '/about#quality']
        ]
    };

    function buildDesktopMenus() {
        var nav = $('header nav');
        if (!nav) return;
        $$('button', nav).forEach(function (button) {
            var label = button.textContent.trim();
            var items = navigation[label];
            if (!items) return;
            var parent = button.parentElement;
            if (!parent || parent.querySelector('.uc-nav-dropdown')) return;
            parent.classList.add('uc-nav-parent');

            var dropdown = document.createElement('div');
            dropdown.className = 'uc-nav-dropdown';

            var card = document.createElement('div');
            card.className = 'uc-nav-dropdown-card';
            items.forEach(function (item) {
                var a = document.createElement('a');
                a.href = item[1];
                a.textContent = item[0];
                card.appendChild(a);
            });
            dropdown.appendChild(card);
            parent.appendChild(dropdown);
        });
    }

    /* ---------------------------------------------------------------------
       Mobile menu
       --------------------------------------------------------------------- */
    var mobileMenu = null;
    var mobileToggle = null;

    function closeMobileMenu() {
        if (!mobileMenu) return;
        mobileMenu.classList.remove('is-open');
        if (mobileToggle) mobileToggle.setAttribute('aria-expanded', 'false');
    }

    function buildMobileMenu() {
        var header = $('header');
        if (!header) return;
        mobileToggle = $('button[aria-label="Open menu"]', header);
        if (!mobileToggle) return;

        mobileMenu = document.createElement('div');
        mobileMenu.id = 'uc-mobile-menu';
        mobileMenu.className = 'uc-mobile-menu';

        Object.keys(navigation).forEach(function (group) {
            var section = document.createElement('div');
            section.className = 'uc-mobile-group';

            var title = document.createElement('div');
            title.className = 'uc-mobile-title';
            title.textContent = group;
            section.appendChild(title);

            navigation[group].forEach(function (item) {
                var a = document.createElement('a');
                a.href = item[1];
                a.textContent = item[0];
                section.appendChild(a);
            });
            mobileMenu.appendChild(section);
        });

        var company = document.createElement('div');
        company.className = 'uc-mobile-group';
        var companyTitle = document.createElement('div');
        companyTitle.className = 'uc-mobile-title';
        companyTitle.textContent = 'Company';
        company.appendChild(companyTitle);

        var contact = document.createElement('a');
        contact.href = '/contact';
        contact.textContent = 'Contact';
        company.appendChild(contact);

        var search = document.createElement('button');
        search.type = 'button';
        search.textContent = 'Search MPN';
        search.addEventListener('click', function () {
            closeMobileMenu();
            openSearch();
        });
        company.appendChild(search);

        var rfq = document.createElement('button');
        rfq.type = 'button';
        rfq.className = 'uc-mobile-cta';
        rfq.textContent = 'Submit RFQ';
        rfq.addEventListener('click', function () {
            closeMobileMenu();
            goToRfq();
        });
        company.appendChild(rfq);
        mobileMenu.appendChild(company);

        header.appendChild(mobileMenu);

        mobileToggle.addEventListener('click', function (event) {
            event.preventDefault();
            var isOpen = mobileMenu.classList.toggle('is-open');
            mobileToggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        });
    }

    /* ---------------------------------------------------------------------
       Search modal
       --------------------------------------------------------------------- */
    var searchModal = null;
    var searchInput = null;
    var searchError = null;

    function openSearch() {
        if (!searchModal) return;
        searchModal.classList.add('is-open');
        searchModal.setAttribute('aria-hidden', 'false');
        if (searchError) {
            searchError.textContent = '';
            searchError.classList.add('uc-hidden');
        }
        if (searchInput) {
            window.setTimeout(function () { searchInput.focus(); }, 40);
        }
    }

    function closeSearch() {
        if (!searchModal) return;
        searchModal.classList.remove('is-open');
        searchModal.setAttribute('aria-hidden', 'true');
    }

    function buildSearchModal() {
        searchModal = document.createElement('div');
        searchModal.id = 'uc-search-modal';
        searchModal.className = 'uc-modal';
        searchModal.setAttribute('aria-hidden', 'true');
        searchModal.innerHTML = '' +
            '<div class="uc-modal-backdrop" data-uc-close></div>' +
            '<div class="uc-modal-panel" role="dialog" aria-modal="true" aria-labelledby="uc-search-title">' +
                '<div class="uc-modal-head">' +
                    '<h2 id="uc-search-title" class="uc-modal-title">Search MPN</h2>' +
                    '<button type="button" class="uc-icon-btn" data-uc-close aria-label="Close search">&times;</button>' +
                '</div>' +
                '<p class="uc-search-hint">Enter a manufacturer part number to view specs, datasheet and lifecycle details, then request a quote.</p>' +
                '<form id="uc-search-form" class="uc-search-form">' +
                    '<input id="uc-search-input" class="uc-search-input" type="text" placeholder="e.g. STM32H743ZIT6" autocomplete="off" required>' +
                    '<button type="submit" class="uc-btn uc-btn-primary">Search</button>' +
                '</form>' +
                '<div id="uc-search-error" class="uc-search-error uc-hidden"></div>' +
            '</div>';
        document.body.appendChild(searchModal);

        searchInput = $('#uc-search-input', searchModal);
        searchError = $('#uc-search-error', searchModal);

        $$('[data-uc-close]', searchModal).forEach(function (element) {
            element.addEventListener('click', closeSearch);
        });

        var form = $('#uc-search-form', searchModal);
        if (form) {
            form.addEventListener('submit', function (event) {
                event.preventDefault();
                var value = (searchInput.value || '').trim();
                if (!value) {
                    searchError.textContent = 'Please enter a manufacturer part number.';
                    searchError.classList.remove('uc-hidden');
                    searchInput.focus();
                    return;
                }
                searchError.classList.add('uc-hidden');
                window.location.href = '/part/' + encodeURIComponent(value);
            });
        }
    }

    /* ---------------------------------------------------------------------
       Seven-step verification panel
       --------------------------------------------------------------------- */
    var verificationSteps = [
        {
            code: 'IQC',
            title: 'Incoming inspection',
            blurb: 'Packaging, MSL bag, COC, lot/date code cross-check against the originating manufacturer datasheet.',
            sample: 'Package integrity: PASS · MSL 3 desiccant intact · Lot 2417, qty 312'
        },
        {
            code: 'VIS',
            title: 'Visual & microscopy',
            blurb: '20×–200× optical inspection. Surface texture, laser-mark integrity, lead finish, blacktop and remarking checks.',
            sample: 'Surface texture homogeneous · No remarking · Laser-mark depth nominal'
        },
        {
            code: 'XRY',
            title: 'X-ray analysis',
            blurb: 'Internal die and bond-wire imaging. Detects sanded packages, wire-bond mismatches, void content.',
            sample: 'Die size 7.1×7.0 mm matches reference · Wire bonds: 144/144 nominal'
        },
        {
            code: 'DCP',
            title: 'Decapsulation',
            blurb: 'Acid/laser decap on sample units. Die markings verified against manufacturer-published die photos.',
            sample: 'Die mark: ST H7 R5 — matches manufacturer reference image'
        },
        {
            code: 'XRF',
            title: 'XRF material analysis',
            blurb: 'Elemental composition of lead finish and substrate. Validates RoHS and detects re-tinning.',
            sample: 'Pb: 0.02% · Sn: 99.7% — within RoHS bounds, no re-tinning detected'
        },
        {
            code: 'ELE',
            title: 'Electrical & functional',
            blurb: 'Curve-trace, programming-test and full functional validation against datasheet limits over temperature.',
            sample: '100% functional pass over −40 °C…+85 °C, 312/312 units'
        },
        {
            code: 'COC',
            title: 'Certificate of conformance',
            blurb: 'Lot-traceable report provided on request and retained on file. Auditable and signed.',
            sample: 'CoC #UC-2417-STM32 issued · Signed and retained on file'
        }
    ];

    function initSteps() {
        var section = document.getElementById('verification');
        if (!section) return;
        var desktopButtons = $$('button[aria-label^="Step "]', section);
        var mobileWrap = section.querySelector('div.md\\:hidden');
        var mobileButtons = mobileWrap ? $$('button', mobileWrap) : [];
        var titleElement = section.querySelector('h3');
        if (!titleElement || desktopButtons.length !== verificationSteps.length) return;
        var panel = titleElement.parentElement;
        var descriptionElement = titleElement.nextElementSibling;
        var grid = panel.querySelector('div.mt-6.grid');
        var sampleElement = grid ? grid.children[0].children[1] : null;
        var headerElement = panel.firstElementChild;
        var codeElement = headerElement ? headerElement.lastElementChild : null;
        var counterElement = $$('span', panel).filter(function (span) {
            return span.textContent.indexOf('/ 07') !== -1;
        })[0] || null;
        var progressElement = $$('div', section).filter(function (div) {
            return div.classList.contains('bg-accent2') && div.classList.contains('top-7');
        })[0] || null;

        function setActive(index) {
            var step = verificationSteps[index];
            if (!step) return;

            desktopButtons.forEach(function (button, buttonIndex) {
                var active = buttonIndex === index;
                var circle = button.children[0];
                var codeLabel = button.children[1];
                var titleLabel = button.children[2];

                if (circle) {
                    circle.className = active
                        ? 'relative h-14 w-14 rounded-full border flex items-center justify-center transition bg-accent2 border-accent2 text-white node-active'
                        : 'relative h-14 w-14 rounded-full border flex items-center justify-center transition bg-white/5 border-white/20 text-white/75 group-hover:border-white/50';
                }
                if (codeLabel) {
                    codeLabel.className = active
                        ? 'mt-3 mono text-[11px] tracking-widest text-white'
                        : 'mt-3 mono text-[11px] tracking-widest text-white/55';
                }
                if (titleLabel) {
                    titleLabel.className = active
                        ? 'mt-1 text-[12px] leading-tight text-center w-[88px] text-white'
                        : 'mt-1 text-[12px] leading-tight text-center w-[88px] text-white/60';
                }
            });

            mobileButtons.forEach(function (button, buttonIndex) {
                button.className = buttonIndex === index
                    ? 'shrink-0 flex items-center gap-2 px-3 h-10 rounded-md border bg-accent2 border-accent2 text-white'
                    : 'shrink-0 flex items-center gap-2 px-3 h-10 rounded-md border bg-white/5 border-white/15 text-white/70';
            });

            if (counterElement) counterElement.textContent = String(index + 1).padStart(2, '0') + ' / 07';
            if (codeElement) codeElement.textContent = step.code;
            if (titleElement) titleElement.textContent = step.title;
            if (descriptionElement) descriptionElement.textContent = step.blurb;
            if (sampleElement) sampleElement.textContent = step.sample;
            if (progressElement) progressElement.style.width = 'calc((100% - 56px) * ' + (index / (verificationSteps.length - 1)) + ')';
        }

        desktopButtons.forEach(function (button, index) {
            button.addEventListener('mouseenter', function () { setActive(index); });
            button.addEventListener('focus', function () { setActive(index); });
            button.addEventListener('click', function () { setActive(index); });
        });
        mobileButtons.forEach(function (button, index) {
            button.addEventListener('click', function () { setActive(index); });
        });

        setActive(2);
    }

    /* ---------------------------------------------------------------------
       Quick RFQ panel
       --------------------------------------------------------------------- */
    function initQuickRfq() {
        var form = document.getElementById('quick-rfq');
        if (!form) return;
        var status = document.createElement('div');
        status.id = 'quick-rfq-status';
        status.className = 'uc-rfq-status uc-hidden';
        form.appendChild(status);

        var mpnInput = form.querySelector('input[placeholder^="e.g. STM32"]');
        var quantityInput = form.querySelector('input[type="number"]');
        var emailInput = form.querySelector('input[type="email"]');
        var submitButton = form.querySelector('button[type="submit"]');
        var csrfMeta = document.querySelector('meta[name="csrf-token"]');

        form.addEventListener('submit', function (event) {
            event.preventDefault();
            if (!mpnInput || !quantityInput || !emailInput) return;

            var mpn = mpnInput.value.trim();
            var quantity = quantityInput.value.trim();
            var email = emailInput.value.trim();

            status.className = 'uc-rfq-status uc-hidden';
            status.textContent = '';

            if (!mpn || !email) {
                status.className = 'uc-rfq-status is-error';
                status.textContent = 'Please enter a part number and your email address.';
                return;
            }

            if (submitButton) submitButton.disabled = true;

            var payload = {
                mpn: mpn,
                quantity: quantity,
                email: email,
                name: 'Website visitor',
                message: 'Quick RFQ submitted from the homepage.'
            };

            fetch('/api/quote', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfMeta ? csrfMeta.content : ''
                },
                body: JSON.stringify(payload)
            }).then(function (response) {
                return response.json().catch(function () { return {}; }).then(function (data) {
                    return { response: response, data: data };
                });
            }).then(function (result) {
                if (result.response.ok && result.data.ok) {
                    status.className = 'uc-rfq-status is-success';
                    status.textContent = 'Thank you — your RFQ reference is ' + result.data.reference +
                        '. Our sourcing team will reply shortly.';
                    form.reset();
                } else if (result.response.status === 429) {
                    status.className = 'uc-rfq-status is-error';
                    status.textContent = 'Please wait a moment and try again, or email peggy@unichip.hk.';
                } else if (result.response.status === 400) {
                    status.className = 'uc-rfq-status is-error';
                    status.textContent = 'Please check the part number, quantity and email address.';
                } else {
                    status.className = 'uc-rfq-status is-error';
                    status.textContent = 'Something went wrong. Please try again or email peggy@unichip.hk.';
                }
            }).catch(function () {
                status.className = 'uc-rfq-status is-error';
                status.textContent = 'Something went wrong. Please try again or email peggy@unichip.hk.';
            }).then(function () {
                if (submitButton) submitButton.disabled = false;
            });
        });
    }

    /* ---------------------------------------------------------------------
       Cookie banner and preferences
       --------------------------------------------------------------------- */
    var COOKIE_KEY = 'uc_cookie_consent_v1';
    var cookieBanner = null;
    var cookieModal = null;

    function readConsent() {
        try {
            var raw = window.localStorage.getItem(COOKIE_KEY);
            if (!raw) return null;
            var value = JSON.parse(raw);
            return {
                essential: true,
                analytics: !!value.analytics,
                marketing: !!value.marketing
            };
        } catch (error) {
            return null;
        }
    }

    function writeConsent(value) {
        try {
            window.localStorage.setItem(COOKIE_KEY, JSON.stringify({
                essential: true,
                analytics: !!value.analytics,
                marketing: !!value.marketing
            }));
        } catch (error) {
            /* Storage may be unavailable; the banner can still be dismissed for this visit. */
        }
    }

    function hideCookieBanner() {
        if (cookieBanner) cookieBanner.classList.remove('is-open');
    }

    function openCookieSettings() {
        if (!cookieModal) return;
        var consent = readConsent() || { essential: true, analytics: false, marketing: false };
        var analytics = $('#uc-cookie-analytics', cookieModal);
        var marketing = $('#uc-cookie-marketing', cookieModal);
        if (analytics) analytics.checked = consent.analytics;
        if (marketing) marketing.checked = consent.marketing;
        cookieModal.classList.add('is-open');
        cookieModal.setAttribute('aria-hidden', 'false');
    }

    function closeCookieSettings() {
        if (!cookieModal) return;
        cookieModal.classList.remove('is-open');
        cookieModal.setAttribute('aria-hidden', 'true');
    }

    function buildCookieUI() {
        cookieBanner = document.createElement('div');
        cookieBanner.id = 'uc-cookie-banner';
        cookieBanner.className = 'uc-cookie-banner';
        cookieBanner.innerHTML = '' +
            '<div class="uc-cookie-title">We use cookies</div>' +
            '<p class="uc-cookie-copy">Essential cookies keep the site working (security, your session). With your permission we also use analytics cookies to understand how the site is used. You can opt out now or at any time from Cookie settings in the footer. See our <a href="/cookies">Cookie Policy</a>.</p>' +
            '<div class="uc-cookie-actions">' +
                '<button type="button" class="uc-btn uc-btn-text" data-uc-cookie-options>Change options</button>' +
                '<button type="button" class="uc-btn uc-btn-secondary" data-uc-cookie-optout>Opt out</button>' +
                '<button type="button" class="uc-btn uc-btn-primary" data-uc-cookie-accept>OK</button>' +
            '</div>';
        document.body.appendChild(cookieBanner);

        $$('[data-uc-cookie-options]', cookieBanner).forEach(function (button) {
            button.addEventListener('click', openCookieSettings);
        });
        $$('[data-uc-cookie-optout]', cookieBanner).forEach(function (button) {
            button.addEventListener('click', function () {
                writeConsent({ analytics: false, marketing: false });
                hideCookieBanner();
            });
        });
        $$('[data-uc-cookie-accept]', cookieBanner).forEach(function (button) {
            button.addEventListener('click', function () {
                writeConsent({ analytics: true, marketing: true });
                hideCookieBanner();
            });
        });

        cookieModal = document.createElement('div');
        cookieModal.id = 'uc-cookie-modal';
        cookieModal.className = 'uc-modal';
        cookieModal.setAttribute('aria-hidden', 'true');
        cookieModal.style.zIndex = '100';
        cookieModal.innerHTML = '' +
            '<div class="uc-modal-backdrop" data-uc-cookie-close></div>' +
            '<div class="uc-modal-panel" role="dialog" aria-modal="true" aria-labelledby="uc-cookie-title">' +
                '<div class="uc-modal-head">' +
                    '<h2 id="uc-cookie-title" class="uc-modal-title">Cookie settings</h2>' +
                    '<button type="button" class="uc-icon-btn" data-uc-cookie-close aria-label="Close cookie settings">&times;</button>' +
                '</div>' +
                '<p class="uc-search-hint">Choose which cookies you allow. Essential cookies are required for the site to function.</p>' +
                '<div class="uc-cookie-options">' +
                    '<div class="uc-cookie-option">' +
                        '<div><div class="uc-cookie-option-name">Essential</div><div class="uc-cookie-option-note">Always on — required for the site to function.</div></div>' +
                        '<input type="checkbox" checked disabled aria-label="Essential cookies are always on">' +
                    '</div>' +
                    '<div class="uc-cookie-option">' +
                        '<div><div class="uc-cookie-option-name">Analytics</div><div class="uc-cookie-option-note">Helps us understand how the site is used.</div></div>' +
                        '<input id="uc-cookie-analytics" type="checkbox" aria-label="Analytics cookies">' +
                    '</div>' +
                    '<div class="uc-cookie-option">' +
                        '<div><div class="uc-cookie-option-name">Marketing</div><div class="uc-cookie-option-note">Used to measure advertising.</div></div>' +
                        '<input id="uc-cookie-marketing" type="checkbox" aria-label="Marketing cookies">' +
                    '</div>' +
                '</div>' +
                '<div class="uc-cookie-actions" style="justify-content:flex-end">' +
                    '<button type="button" class="uc-btn uc-btn-secondary" data-uc-cookie-close>Cancel</button>' +
                    '<button type="button" class="uc-btn uc-btn-primary" id="uc-cookie-save">Save choices</button>' +
                '</div>' +
            '</div>';
        document.body.appendChild(cookieModal);

        $$('[data-uc-cookie-close]', cookieModal).forEach(function (element) {
            element.addEventListener('click', closeCookieSettings);
        });

        var save = $('#uc-cookie-save', cookieModal);
        if (save) {
            save.addEventListener('click', function () {
                var analytics = $('#uc-cookie-analytics', cookieModal);
                var marketing = $('#uc-cookie-marketing', cookieModal);
                writeConsent({
                    analytics: !!(analytics && analytics.checked),
                    marketing: !!(marketing && marketing.checked)
                });
                closeCookieSettings();
                hideCookieBanner();
            });
        }

        $$('button').forEach(function (button) {
            if (button.textContent.trim() === 'Cookie settings') {
                button.addEventListener('click', function (event) {
                    event.preventDefault();
                    openCookieSettings();
                });
            }
        });

        if (!readConsent()) {
            cookieBanner.classList.add('is-open');
        }
    }

    /* ---------------------------------------------------------------------
       Global actions
       --------------------------------------------------------------------- */
    function initActions() {
        $$('button').forEach(function (button) {
            var label = button.textContent.trim();
            if (label === 'Submit RFQ') {
                button.addEventListener('click', function (event) {
                    event.preventDefault();
                    goToRfq();
                });
            } else if (label === 'Full form & BOM upload') {
                button.addEventListener('click', function (event) {
                    event.preventDefault();
                    window.location.href = '/contact';
                });
            }
        });

        $$('[data-search-open]').forEach(function (link) {
            link.addEventListener('click', function (event) {
                event.preventDefault();
                openSearch();
            });
        });

        document.addEventListener('keydown', function (event) {
            if (event.key !== 'Escape') return;
            if (searchModal && searchModal.classList.contains('is-open')) closeSearch();
            if (cookieModal && cookieModal.classList.contains('is-open')) closeCookieSettings();
        });
    }

    function init() {
        buildDesktopMenus();
        buildMobileMenu();
        buildSearchModal();
        buildCookieUI();
        initSteps();
        initQuickRfq();
        initActions();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
