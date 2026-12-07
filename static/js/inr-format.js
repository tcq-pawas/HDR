// Format INR amounts in Indian numbering (Lakh / Crore) across all pages.
// Rewrites text nodes like "₹5000000" into "₹50 L" / "₹1.5 Cr" etc.
(function () {
    'use strict';

    function formatInr(amount) {
        var n = parseFloat(String(amount).replace(/,/g, ''));
        if (!isFinite(n)) {
            return null;
        }
        function trimNum(v) {
            return parseFloat(v.toFixed(2)).toString();
        }
        if (n >= 10000000) {
            return trimNum(n / 10000000) + ' Cr';
        }
        if (n >= 100000) {
            return trimNum(n / 100000) + ' L';
        }
        return n.toLocaleString('en-IN');
    }

    var pattern = /₹\s*([\d,]+(?:\.\d+)?)/g;

    function processText(text) {
        return text.replace(pattern, function (match, num) {
            var formatted = formatInr(num);
            return formatted === null ? match : '₹' + formatted;
        });
    }

    function formatContainer(root) {
        var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
            acceptNode: function (node) {
                if (!node.nodeValue || node.nodeValue.indexOf('₹') === -1) {
                    return NodeFilter.FILTER_REJECT;
                }
                var p = node.parentElement;
                if (!p) {
                    return NodeFilter.FILTER_REJECT;
                }
                var tag = p.tagName;
                if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'TEXTAREA') {
                    return NodeFilter.FILTER_REJECT;
                }
                return NodeFilter.FILTER_ACCEPT;
            }
        });

        var node;
        while ((node = walker.nextNode())) {
            var updated = processText(node.nodeValue);
            if (updated !== node.nodeValue) {
                node.nodeValue = updated;
            }
        }
    }

    formatContainer(document.body);

    // Re-format amounts injected later via AJAX / modals / innerHTML
    var observer = new MutationObserver(function (mutations) {
        mutations.forEach(function (mutation) {
            if (mutation.type === 'characterData') {
                var updated = processText(mutation.target.nodeValue || '');
                if (updated !== mutation.target.nodeValue) {
                    mutation.target.nodeValue = updated;
                }
            } else {
                mutation.addedNodes.forEach(function (added) {
                    if (added.nodeType === Node.ELEMENT_NODE) {
                        formatContainer(added);
                    } else if (added.nodeType === Node.TEXT_NODE && added.nodeValue && added.nodeValue.indexOf('₹') !== -1) {
                        var updated = processText(added.nodeValue);
                        if (updated !== added.nodeValue) {
                            added.nodeValue = updated;
                        }
                    }
                });
            }
        });
    });

    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
})();
