import 'package:flutter/material.dart';
import 'core/api_client.dart';
import 'features/doctor/doctor_home.dart';
import 'features/patient/patient_home.dart';
import 'features/staff/staff_home.dart';

void main() {
  runApp(const CareFlowMobileApp());
}

class CareFlowMobileApp extends StatelessWidget {
  const CareFlowMobileApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'CareFlow Mobile',
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF0F2942),
          secondary: const Color(0xFF0D9488),
        ),
      ),
      home: const RoleRouterHome(),
    );
  }
}

class RoleRouterHome extends StatefulWidget {
  const RoleRouterHome({super.key});

  @override
  State<RoleRouterHome> createState() => _RoleRouterHomeState();
}

class _RoleRouterHomeState extends State<RoleRouterHome> {
  final _api = CareFlowMobileApi();
  final _emailCtrl = TextEditingController(text: 'patient@raccicu.in');
  final _passCtrl = TextEditingController();
  String? _roleKey;
  String? _error;

  Future<void> _handleLogin() async {
    setState(() => _error = null);
    try {
      final res = await _api.login(_emailCtrl.text.trim(), _passCtrl.text);
      final memberships = res['user']['memberships'] as List<dynamic>;
      setState(() {
        _roleKey = memberships.isNotEmpty ? memberships.first['role_key'] as String : 'patient';
      });
    } catch (e) {
      setState(() => _error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_roleKey == 'doctor' || _roleKey == 'icu_doctor' || _roleKey == 'duty_doctor') {
      return DoctorHomeScreen(api: _api);
    }
    if (_roleKey == 'nurse' || _roleKey == 'pharmacist' || _roleKey == 'lab_technician') {
      return StaffHomeScreen(api: _api);
    }
    if (_roleKey != null) {
      return PatientHomeScreen(api: _api);
    }

    return Scaffold(
      appBar: AppBar(title: const Text('CareFlow Mobile Sign In')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            TextField(controller: _emailCtrl, decoration: const InputDecoration(labelText: 'Email')),
            const SizedBox(height: 12),
            TextField(controller: _passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(_error!, style: const TextStyle(color: Colors.red)),
            ],
            const SizedBox(height: 20),
            ElevatedButton(onPressed: _handleLogin, child: const Text('Sign In Securely')),
          ],
        ),
      ),
    );
  }
}
