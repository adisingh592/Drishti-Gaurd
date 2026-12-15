package com.drishtiguard.events.service;

import com.drishtiguard.events.api.dto.CameraDto;
import com.drishtiguard.events.repository.CameraRepository;
import java.util.List;
import org.springframework.stereotype.Service;

@Service
public class CameraService {

    private final CameraRepository cameraRepository;

    public CameraService(CameraRepository cameraRepository) {
        this.cameraRepository = cameraRepository;
    }

    public List<CameraDto> listCameras() {
        return cameraRepository.findAll().stream().map(CameraDto::from).toList();
    }
}
