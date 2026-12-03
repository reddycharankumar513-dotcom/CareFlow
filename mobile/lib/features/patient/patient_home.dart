import 'package:flutter/material.dart';
import '../../core/api_client.dart';

class PatientHomeScreen extends StatelessWidget {
  final CareFlowMobileApi api;
  const PatientHomeScreen({super.key, required this.api});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('CareFlow Patient Portal')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          Card(
            child: ListTile(
              leading: Icon(Icons.qr_code_2, color: Color(0xFF0D9488)),
              title: Text('Digital Patient QR & Health Records'),
              subtitle: Text('Fetched on-demand over TLS; never persisted unencrypted locally.'),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.calendar_today, color: Color(0xFF0F2942)),
              title: Text('Book Appointments & Live Token Status'),
              subtitle: Text('Connects to /api/v1/erp/appointments and /erp/queues'),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.local_pharmacy, color: Color(0xFF0D9488)),
              title: Text('Verified Medicine Orders & Diagnostic Reports'),
              subtitle: Text('Connects to /api/v1/ecosystem/pharmacy/marketplace'),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.support_agent, color: Color(0xFF0F2942)),
              title: Text('Multilingual AI Assistant (EN / TE / HI)'),
              subtitle: Text('Informational guidance + immediate emergency escalation.'),
            ),
          ),
        ],
      ),
    );
  }
}
