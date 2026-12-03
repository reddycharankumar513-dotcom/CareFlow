import 'package:flutter/material.dart';
import '../../core/api_client.dart';

class StaffHomeScreen extends StatelessWidget {
  final CareFlowMobileApi api;
  const StaffHomeScreen({super.key, required this.api});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('CareFlow Nursing & Staff')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          Card(
            child: ListTile(
              leading: Icon(Icons.checklist, color: Color(0xFF0D9488)),
              title: Text('Assigned Nursing Tasks & Shift Handover'),
              subtitle: Text('Connects to /api/v1/critical-care/nursing/tasks'),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.qr_code_scanner, color: Color(0xFF0F2942)),
              title: Text('Authorized Patient & Sample Barcode Scanner'),
              subtitle: Text('Validates patient QR tokens and diagnostic sample barcodes.'),
            ),
          ),
        ],
      ),
    );
  }
}
