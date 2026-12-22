{
    'name': 'Stale UTM Campaign Cleanup',
    'version': '18.0.1.0.0',
    'category': 'Marketing',
    'summary': 'Preview and safely clean up stale UTM campaigns with no linked records.',
    'description': '''
Stale UTM Campaign Cleanup
===========================
Find UTM campaigns that have no linked records, preview them in dry-run mode,
and safely archive or remove them with server-side safety checks.

Features:
- Dry-run scan of utm.campaign records
- Defensive registry scan for any Many2one references to utm.campaign
- Safe cleanup: archive when active field exists, unlink only when still unused
- Server-side recheck before each action
- CSV export of scan results
- Cleanup log for traceability
- Optional scheduled action (disabled by default)
''',
    'author': 'SinasSofts',
    'support': 'ninassofts@gmail.com',
    'license': 'OPL-1',
    'price': 15.0,
    'currency': 'EUR',
    'depends': ['base', 'utm'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/cleanup_log_views.xml',
        'views/cleanup_wizard_views.xml',
        'views/menus.xml',
        'data/ir_cron.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
}
