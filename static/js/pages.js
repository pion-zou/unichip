(function () {
    'use strict';

    var $ = function (selector, root) { return (root || document).querySelector(selector); };
    var $$ = function (selector, root) { return Array.prototype.slice.call((root || document).querySelectorAll(selector)); };

    function escapeHtml(value) {
        return String(value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    /* ---------------------------------------------------------------------
       FAQ accordions
       --------------------------------------------------------------------- */
    var FAQ = {
        // Verification page
        'Do I get photos of my lot?': 'Yes. Inspection photos of every lot are provided as standard, with lab reports when third-party testing is in scope.',
        'Do you stand behind what you ship?': 'Yes. If a verified lot does not conform to what was agreed, we work with you to replace or refund it. The inspection report and certificate of conformance are the record. Specific terms are set per order.',
        'Is verification applied to every order?': 'In-house visual inspection, inspection photos and documentation on every order. Testing and certification through accredited third-party laboratories and partners on request.',
        'How are inspection records kept?': 'Inspection reports and certificates of conformance are retained on file and can be retrieved by reference number on request.',
        'Do you accept customer-supplied test plans?': 'Send your test plan with your RFQ. We will review the in-house inspection and accredited third-party laboratory testing options and quote the available scope.',
        'Are audits possible?': 'Yes, by arrangement. Most customers rely on the inspection photos, reports and CoC.',

        // Why-us page
        'Are you a broker?': 'We are an independent distributor. We source through a network of manufacturer and factory partners, and offer lab verification and certificates of conformance on request. The goal is to make hard-to-find sourcing reliable, not just to resell.',
        'Why not just buy from Mouser or DigiKey?': 'You should, when they have stock. Franchise channels are the right answer for in-stock catalog parts. We are the right answer for parts the franchise channel cannot fill: EOL lines, allocation-bound MPNs, hot shortages, and single-PO global consolidation across multiple manufacturers.',
        'How do you handle authenticity if you’re not franchise?': 'In-house visual inspection, inspection photos and documentation on every order. Testing and certification through accredited third-party laboratories and partners on request.',
        'What if the BOM has confidential MPNs?': 'We treat every BOM as confidential. NDA available before review on request. We never share BOMs with third parties or upstream partners without explicit consent.',
        'Do you ship under our INCOTERMS preference?': 'Yes — EXW, FCA, CIP, CPT, DAP, DDP all supported. We recommend DAP or DDP for first orders so customs is on us. See the logistics page for detail.',
        'Is there a minimum order?': 'No formal minimum, though pricing works best on larger line values. For small, in-stock lines the franchise channel is usually a better fit.',
        'How can we pay?': 'By international bank transfer in USD, EUR, AED, GBP, HKD and other major currencies. The terms for your account are stated on each quote.',
        'Do you handle export-controlled items?': 'We screen orders for sanctions and export-control compliance. ITAR-controlled items are out of scope — we will refer you to a licensed broker. See the export-compliance page.',
        'How fast is a typical first quote?': 'Typically within one business day on standard RFQs, faster on rush. Our purchasing team replies directly.'
    };

    function initFaq() {
        $$('button').forEach(function (button) {
            if (button.dataset.ucFaq) return;
            var question = button.textContent.trim();
            var answer = FAQ[question];
            if (!answer) return;
            button.dataset.ucFaq = '1';

            var item = button.parentElement;
            var answerElement = document.createElement('div');
            answerElement.className = 'hidden px-5 pb-5 text-[14.5px] text-ink2 leading-[1.65] max-w-3xl';
            answerElement.textContent = answer;
            item.appendChild(answerElement);

            button.addEventListener('click', function () {
                var hidden = answerElement.classList.toggle('hidden');
                var icon = button.querySelector('svg');
                if (icon) icon.classList.toggle('rotate-45', !hidden);
            });
        });
    }

    /* ---------------------------------------------------------------------
       Verification page: seven-step detail accordion
       --------------------------------------------------------------------- */
    var STEP_DETAILS = [
        {
            code: 'IQC',
            title: 'Incoming inspection',
            blurb: 'Packaging, MSL bag, COC, lot/date code cross-check against the originating manufacturer datasheet.',
            checks: [
                'Packaging integrity intact',
                'MSL bag desiccant + humidity indicator within spec',
                'Carrier label matches CoC and PO',
                'Date code within agreed window'
            ],
            equipment: [
                { name: 'ESD-controlled handling', model: 'Incoming inspection & storage' }
            ]
        },
        {
            code: 'VIS',
            title: 'Visual & microscopy',
            blurb: '20×–200× optical inspection. Surface texture, laser-mark integrity, lead finish, blacktop and remarking checks.',
            checks: [
                'No remarking / blacktop on surface',
                'Marking condition against an agreed reference',
                'Lead finish homogeneous, no re-tinning',
                'Body marking matches manufacturer reference'
            ],
            equipment: [
                { name: 'Optical microscopy · 20–200×', model: 'Surface, marking & lead-finish inspection' }
            ]
        },
        {
            code: 'XRY',
            title: 'X-ray analysis',
            blurb: 'Internal die and bond-wire imaging. Detects sanded packages, wire-bond mismatches, void content.',
            checks: [
                'Die geometry compared with an agreed reference',
                'Wire bond count and pattern match',
                'Voiding assessed against agreed criteria',
                'No internal package modification'
            ],
            equipment: [
                { name: 'X-ray inspection', model: 'Internal die & bond-wire imaging' }
            ]
        },
        {
            code: 'DCP',
            title: 'Decapsulation',
            blurb: 'Acid/laser decap on sample units. Die markings verified against manufacturer-published die photos.',
            checks: [
                'Die markings match manufacturer reference photo',
                'Mask revision visible and correct',
                'No re-bonded or salvaged dice',
                'Wafer-fab identifier present'
            ],
            equipment: [
                { name: 'Decapsulation · acid/laser', model: 'Die-marking verification on samples' }
            ]
        },
        {
            code: 'XRF',
            title: 'XRF material analysis',
            blurb: 'Elemental composition of lead finish and substrate. Validates RoHS and detects re-tinning.',
            checks: [
                'Material composition checked against order requirements',
                'Sn content within finish spec',
                'No anomalous elemental traces',
                'Substrate composition nominal'
            ],
            equipment: [
                { name: 'XRF material analysis', model: 'Elemental composition / RoHS check' }
            ]
        },
        {
            code: 'ELE',
            title: 'Electrical & functional',
            blurb: 'Curve-trace, programming-test and full functional validation against datasheet limits over temperature.',
            checks: [
                'Functional testing over the agreed temperature range',
                'Power consumption compared with datasheet limits',
                'Programmable parts boot and identify correctly',
                'Curve trace matches reference family'
            ],
            equipment: [
                { name: 'Curve trace & electrical test', model: 'Functional validation to datasheet' },
                { name: 'Device programming', model: 'Boot / identity verification' },
                { name: 'Thermal cycling', model: 'Test over rated temperature' }
            ]
        },
        {
            code: 'COC',
            title: 'Certificate of conformance',
            blurb: 'Lot-traceable report provided on request and retained on file. Auditable and signed.',
            checks: [
                'All upstream records present in manifest',
                'Manifest hashes verify',
                'Inspector signature recorded',
                'Bundle archived to encrypted storage'
            ],
            equipment: []
        }
    ];

    function initStepDetail() {
        var section = document.getElementById('tests');
        if (!section) return;
        var container = section.querySelector('div.rounded-md.border.border-line.bg-white');
        if (!container) return;
        var items = Array.prototype.slice.call(container.children).filter(function (element) {
            return element.tagName === 'DIV';
        });
        if (items.length !== STEP_DETAILS.length) return;

        var details = [];

        items.forEach(function (item, index) {
            var button = item.querySelector('button');
            if (!button) return;
            Array.prototype.slice.call(item.children).forEach(function (child) {
                if (child !== button) item.removeChild(child);
            });

            var step = STEP_DETAILS[index];
            var checks = step.checks.map(function (check) {
                return '<li class="flex items-start gap-2"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="mt-0.5 text-ok shrink-0" aria-hidden="true"><path d="M20 6 9 17l-5-5"></path></svg><span>' + escapeHtml(check) + '</span></li>';
            }).join('');

            var equipment = step.equipment.map(function (entry) {
                return '<div class="rounded-md border border-line p-3 bg-surface/40"><div class="text-[13.5px] text-ink font-medium leading-snug">' + escapeHtml(entry.name) + '</div><div class="mono text-[11.5px] text-muted mt-1">' + escapeHtml(entry.model) + '</div></div>';
            }).join('');
            if (!equipment) {
                equipment = '<div class="text-[12.5px] text-muted">Procedural step — no instrumentation.</div>';
            }

            var detail = document.createElement('div');
            detail.className = 'px-5 pb-6 pt-1 grid md:grid-cols-3 gap-5';
            detail.innerHTML = '' +
                '<div class="md:col-span-2">' +
                    '<div class="caption">WHAT IT CATCHES</div>' +
                    '<p class="mt-2 text-[14px] text-ink2 leading-[1.65]">' + escapeHtml(step.blurb) + '</p>' +
                    '<div class="mt-4 caption">CHECKS TO AGREE</div>' +
                    '<ul class="mt-2 text-[13.5px] text-ink2 space-y-1.5">' + checks + '</ul>' +
                '</div>' +
                '<div>' +
                    '<div class="caption">EQUIPMENT</div>' +
                    '<div class="mt-2 space-y-1.5">' + equipment + '</div>' +
                '</div>';
            item.appendChild(detail);
            details.push(detail);
        });

        var openIndex = 0;

        function update() {
            items.forEach(function (item, index) {
                var button = item.querySelector('button');
                if (!button) return;
                var arrow = button.querySelector('svg.text-muted');
                if (arrow) arrow.classList.toggle('rotate-180', index === openIndex);
                var detail = details[index];
                if (detail) detail.classList.toggle('hidden', index !== openIndex);
            });
        }

        items.forEach(function (item, index) {
            var button = item.querySelector('button');
            if (!button) return;
            button.addEventListener('click', function () {
                openIndex = openIndex === index ? -1 : index;
                update();
            });
        });

        update();
    }

    /* ---------------------------------------------------------------------
       Manufacturer search and category filter
       --------------------------------------------------------------------- */
    var MANUFACTURER_CATEGORIES = {
        'All': null,
        'Analog & mixed': ['analog', 'mixed'],
        'MCU': ['mcu'],
        'FPGA': ['fpga'],
        'Memory': ['memory'],
        'Power': ['power'],
        'RF': ['rf'],
        'Sensors': ['sensors'],
        'Discretes': ['discrete'],
        'Opto': ['opto'],
        'Timing': ['timing'],
        'Connectors': ['connect'],
        'Audio': ['audio'],
        'Logic & misc': ['logic']
    };

    function initManufacturerFilters() {
        var filterBar = document.getElementById('list');
        var firstGroup = document.querySelector('div[id^="L-"]');
        var listRoot = firstGroup ? firstGroup.parentElement : null;
        if (!filterBar || !listRoot) return;
        var cards = $$('div.grid > div', listRoot);
        var buttons = $$('button', filterBar);
        var groups = $$('div[id^="L-"]', listRoot);
        var searchInput = filterBar.querySelector('input[placeholder^="Search by name"]');
        if (!cards.length || !buttons.length) return;

        var activeCategory = 'All';
        var activeClass = 'shrink-0 h-9 px-3 rounded-md border text-[12.5px] transition bg-ink text-white border-ink';
        var inactiveClass = 'shrink-0 h-9 px-3 rounded-md border text-[12.5px] transition bg-white text-ink2 border-line hover:border-ink2';

        var noResults = document.createElement('div');
        noResults.className = 'hidden mt-6 rounded-md border border-line bg-white p-5 text-[14px] text-ink2 leading-[1.6]';
        noResults.textContent = 'No manufacturers match this filter. Try a different search or category.';
        if (groups.length && groups[0].parentElement) {
            groups[0].parentElement.appendChild(noResults);
        }

        function apply() {
            var search = (searchInput ? searchInput.value : '').trim().toLowerCase();
            var allowed = MANUFACTURER_CATEGORIES[activeCategory];
            var total = 0;

            cards.forEach(function (card) {
                var mark = card.children[0] ? card.children[0].textContent.trim() : '';
                var body = card.children[1];
                var top = body && body.children[0];
                var name = top && top.children[0] ? top.children[0].textContent.trim() : '';
                var category = top && top.children[1] ? top.children[1].textContent.trim() : '';
                var matchCategory = !allowed || allowed.indexOf(category) !== -1;
                var needle = search;
                var matchSearch = !needle || name.toLowerCase().indexOf(needle) !== -1 || mark.toLowerCase().indexOf(needle) !== -1;
                var visible = matchCategory && matchSearch;
                card.classList.toggle('hidden', !visible);
                if (visible) total++;
            });

            groups.forEach(function (group) {
                var groupCards = $$('div.grid > div', group);
                var count = groupCards.filter(function (card) {
                    return !card.classList.contains('hidden');
                }).length;
                var countElement = group.querySelector('div.mono.text-muted');
                if (countElement) countElement.textContent = count + ' mfr';
                group.classList.toggle('hidden', count === 0);
            });

            $$('a[href^="#L-"]', listRoot).forEach(function (link) {
                var target = document.getElementById(link.getAttribute('href').slice(1));
                link.classList.toggle('hidden', !target || target.classList.contains('hidden'));
            });

            noResults.classList.toggle('hidden', total > 0);
        }

        buttons.forEach(function (button) {
            button.addEventListener('click', function () {
                activeCategory = button.textContent.trim();
                buttons.forEach(function (other) {
                    other.className = other === button ? activeClass : inactiveClass;
                });
                apply();
            });
        });

        if (searchInput) {
            searchInput.addEventListener('input', apply);
        }

        apply();
    }

    /* ---------------------------------------------------------------------
       Category / industry / other quote buttons
       --------------------------------------------------------------------- */
    function initQuoteButtons() {
        $$('button, a').forEach(function (element) {
            if (element.dataset.ucQuote) return;
            var label = element.textContent.trim();
            if (!label) return;
            if (label.indexOf('Quote this category') !== 0 &&
                label.indexOf('Quote for ') !== 0 &&
                label.indexOf('Quote this') !== 0) return;
            element.dataset.ucQuote = '1';
            element.addEventListener('click', function (event) {
                event.preventDefault();
                window.location.href = '/#quick-rfq';
            });
        });
    }

    /* ---------------------------------------------------------------------
       Full RFQ form with BOM upload
       --------------------------------------------------------------------- */
    function initFullRfq() {
        var form = document.getElementById('full-rfq-form');
        if (!form) return;
        var status = document.getElementById('full-rfq-status');
        var submit = form.querySelector('button[type="submit"]');

        form.addEventListener('submit', function (event) {
            event.preventDefault();

            var mpnField = form.querySelector('[name="mpn"]');
            var bomField = form.querySelector('[name="bom"]');
            var mpn = mpnField ? mpnField.value.trim() : '';
            var hasBom = !!(bomField && bomField.files && bomField.files.length);

            if (!mpn && !hasBom) {
                if (status) {
                    status.className = 'mt-3 text-[13.5px] text-err';
                    status.textContent = 'Please enter a part number or upload a BOM.';
                }
                return;
            }
            if (!form.reportValidity()) return;

            if (submit) submit.disabled = true;
            if (status) {
                status.className = 'mt-3 text-[13.5px] text-ink2';
                status.textContent = 'Sending your request…';
            }

            fetch('/api/quote', {
                method: 'POST',
                body: new FormData(form),
                headers: { 'Accept': 'application/json' }
            }).then(function (response) {
                return response.json().then(function (body) {
                    return { ok: response.ok, body: body };
                }).catch(function () {
                    return { ok: false, body: { error: 'The server returned an unexpected response. Please try again.' } };
                });
            }).then(function (result) {
                if (result.ok && result.body && result.body.ok) {
                    if (status) {
                        status.className = 'mt-3 text-[13.5px] text-ok';
                        status.textContent = 'Thank you. Your reference is ' + result.body.reference + '. We will reply by email.';
                    }
                    form.reset();
                } else {
                    if (status) {
                        status.className = 'mt-3 text-[13.5px] text-err';
                        status.textContent = (result.body && result.body.error)
                            ? result.body.error
                            : 'Could not submit the request. Please try again.';
                    }
                }
            }).catch(function () {
                if (status) {
                    status.className = 'mt-3 text-[13.5px] text-err';
                    status.textContent = 'Network error. Please check your connection and try again.';
                }
            }).finally(function () {
                if (submit) submit.disabled = false;
            });
        });
    }

    /* ---------------------------------------------------------------------
       Contact form
       --------------------------------------------------------------------- */
    function initContactForm() {
        var form = document.getElementById('contactForm');
        if (!form) return;
        var result = document.getElementById('contactResult');
        var submit = document.getElementById('contactSubmit');

        form.addEventListener('submit', function (event) {
            event.preventDefault();
            if (!form.reportValidity()) return;

            var token = form.querySelector('input[name="csrf_token"]');
            var data = {};
            new FormData(form).forEach(function (value, key) {
                data[key] = value;
            });

            if (submit) submit.disabled = true;
            if (result) {
                result.className = 'mt-3 text-[13.5px] text-ink2';
                result.textContent = 'Sending your message…';
            }

            fetch('/contact', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': token ? token.value : ''
                },
                body: JSON.stringify(data)
            }).then(function (response) {
                return response.json().then(function (body) {
                    return { ok: response.ok, body: body };
                }).catch(function () {
                    return { ok: false, body: { error: 'The server returned an unexpected response. Please try again.' } };
                });
            }).then(function (outcome) {
                if (outcome.ok && outcome.body && !outcome.body.error) {
                    if (result) {
                        result.className = 'mt-3 text-[13.5px] text-ok';
                        result.textContent = outcome.body.message || 'Thank you. We have received your message.';
                    }
                    form.reset();
                    if (window.turnstile && typeof window.turnstile.reset === 'function') {
                        window.turnstile.reset();
                    }
                } else {
                    if (result) {
                        result.className = 'mt-3 text-[13.5px] text-err';
                        result.textContent = (outcome.body && outcome.body.error)
                            ? outcome.body.error
                            : 'Could not send the message. Please try again.';
                    }
                }
            }).catch(function () {
                if (result) {
                    result.className = 'mt-3 text-[13.5px] text-err';
                    result.textContent = 'Network error. Please check your connection and try again.';
                }
            }).finally(function () {
                if (submit) submit.disabled = false;
            });
        });
    }

    function init() {
        initFaq();
        initStepDetail();
        initManufacturerFilters();
        initQuoteButtons();
        initFullRfq();
        initContactForm();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
