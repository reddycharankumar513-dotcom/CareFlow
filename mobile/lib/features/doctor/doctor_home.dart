import 'package:flutter/material.dart';
import '../../core/api_client.dart';

class DoctorHomeScreen extends StatelessWidget {
  final CareFlowMobileApi api;
  const DoctorHomeScreen({super.key, required this.api});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('CareFlow Clinician Workspace')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          Card(
            child: ListTile(
              leading: Icon(Icons.medical_services, color: Color(0xFF0F2942)),
              title: Text('Today\'s Appointment Queue & ICU Rounds'),
              subtitle: Text('Review patient EHR, allergies, and verified diagnostic reports.'),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.fact_check, color: Color(0xFF0D9488)),
              title: Text('AI Draft Clinical Notes & HITL Approvals'),
              subtitle: Text('Approve or reject AI-drafted discharge summaries and prescriptions.'),
            ),
          ),
        ],
      ),
    );
  }
}
